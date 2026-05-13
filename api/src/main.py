from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from datetime import datetime, timezone

import httpx
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from . import db
from .config import Settings, get_settings
from .jellyfin_client import JellyfinClient
from .llm_client import LLMClient
from .models import (
    HealthResponse,
    JellyfinItem,
    LLMPick,
    PickOut,
    PicksResponse,
    RegenerateResponse,
)
from .pick_generator import generate_picks, select_candidate_pool

logger = logging.getLogger("ai-picks")
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    db.init_db(settings.db_path)
    logger.info("DB ready at %s", settings.db_path)
    yield


app = FastAPI(title="Jellyfin AI Picks", version="0.1.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


def _poster_url(settings: Settings, item_id: str) -> str:
    return f"{settings.jellyfin_url}/Items/{item_id}/Images/Primary?maxHeight=600"


def _web_url(settings: Settings, item_id: str) -> str:
    return f"{settings.jellyfin_url}/web/index.html#!/details?id={item_id}"


def _pick_out(settings: Settings, pick: LLMPick, item: JellyfinItem | None) -> PickOut:
    return PickOut(
        item_id=pick.jellyfin_item_id,
        title=item.name if item else pick.title,
        year=item.year if item else None,
        type=item.type if item else "",
        overview=item.overview if item else "",
        genres=item.genres if item else [],
        runtime_minutes=item.runtime_minutes if item else None,
        poster_url=_poster_url(settings, pick.jellyfin_item_id),
        jellyfin_web_url=_web_url(settings, pick.jellyfin_item_id),
        confidence=pick.confidence,
        category=pick.category,
        reason=pick.reason,
    )


async def _hydrate_items(jf: JellyfinClient, settings: Settings, ids: list[str]) -> dict[str, JellyfinItem]:
    if not ids:
        return {}
    params = {
        "Ids": ",".join(ids),
        "Fields": "Genres,Overview,RunTimeTicks,ProductionYear",
    }
    r = await jf._client.get(f"/Users/{settings.jellyfin_user_id}/Items", params=params)
    r.raise_for_status()
    items = [JellyfinItem(**i) for i in r.json().get("Items", [])]
    return {i.id: i for i in items}


@app.get("/picks", response_model=PicksResponse)
async def get_picks() -> PicksResponse:
    settings = get_settings()
    latest = db.get_latest_batch(settings.db_path, settings.jellyfin_user_id)
    if latest is None:
        raise HTTPException(404, "No picks generated yet — call POST /regenerate")
    batch_id, generated_at, model, picks = latest

    async with JellyfinClient(settings.jellyfin_url, settings.jellyfin_api_key) as jf:
        items_by_id = await _hydrate_items(jf, settings, [p.jellyfin_item_id for p in picks])

    return PicksResponse(
        batch_id=batch_id,
        generated_at=generated_at,
        model=model,
        picks=[_pick_out(settings, p, items_by_id.get(p.jellyfin_item_id)) for p in picks],
    )


@app.post("/regenerate", response_model=RegenerateResponse)
async def regenerate() -> RegenerateResponse:
    settings = get_settings()
    logger.info("Regenerate started (model=%s)", settings.llm_model)

    async with JellyfinClient(settings.jellyfin_url, settings.jellyfin_api_key) as jf:
        history = await jf.get_recent_history(settings.jellyfin_user_id, days=settings.history_days)
        unwatched = await jf.get_unwatched_library(settings.jellyfin_user_id)

        blacklist = db.get_blacklist(settings.db_path, settings.jellyfin_user_id)
        unwatched = [u for u in unwatched if u.id not in blacklist]

        candidates = select_candidate_pool(history, unwatched, settings.candidate_pool_size)
        logger.info("History=%d, unwatched=%d, candidates=%d", len(history), len(unwatched), len(candidates))

        if not candidates:
            raise HTTPException(400, "No unwatched candidates available")

        async with LLMClient(settings.llm_base_url, settings.llm_api_key, settings.llm_model,
                             timeout=settings.llm_timeout_seconds) as llm:
            picks = await generate_picks(
                llm,
                history,
                candidates,
                picks_count=settings.picks_count,
                safe_bet_ratio=settings.safe_bet_ratio,
            )

        if not picks:
            raise HTTPException(502, "LLM returned no valid picks (all ids out of pool)")

        batch_id, generated_at = db.save_batch(
            settings.db_path,
            user_id=settings.jellyfin_user_id,
            model=settings.llm_model,
            picks=picks,
        )
        logger.info("Saved batch %d with %d picks", batch_id, len(picks))

        collection_written = False
        if settings.collection_write_enabled:
            try:
                cid = await jf.get_or_create_collection(settings.collection_name, settings.jellyfin_user_id)
                await jf.set_collection_items(cid, [p.jellyfin_item_id for p in picks])
                collection_written = True
                logger.info("Wrote %d items to collection %s", len(picks), settings.collection_name)
            except httpx.HTTPError as e:
                logger.warning("Collection write failed: %s", e)

    await _push_uptime_kuma(settings, ok=True)

    return RegenerateResponse(
        batch_id=batch_id,
        generated_at=generated_at,
        pick_count=len(picks),
        collection_written=collection_written,
    )


@app.get("/health", response_model=HealthResponse)
async def health() -> HealthResponse:
    settings = get_settings()
    async with JellyfinClient(settings.jellyfin_url, settings.jellyfin_api_key) as jf:
        jf_ok = await jf.ping()
    async with LLMClient(settings.llm_base_url, settings.llm_api_key, settings.llm_model) as llm:
        llm_ok = await llm.ping()
    last = db.get_latest_batch_at(settings.db_path, settings.jellyfin_user_id)
    return HealthResponse(
        status="ok" if (jf_ok and llm_ok) else "degraded",
        jellyfin_reachable=jf_ok,
        llm_reachable=llm_ok,
        last_batch_at=last,
    )


async def _push_uptime_kuma(settings: Settings, *, ok: bool) -> None:
    if not settings.uptime_kuma_push_url:
        return
    try:
        async with httpx.AsyncClient(timeout=5.0) as c:
            await c.get(
                settings.uptime_kuma_push_url,
                params={"status": "up" if ok else "down", "msg": "regenerate"},
            )
    except httpx.HTTPError as e:
        logger.warning("Uptime Kuma push failed: %s", e)
