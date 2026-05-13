from __future__ import annotations

import logging
from collections import Counter
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path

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
    StudioSyncEntry,
    StudioSyncResponse,
)
from .pick_generator import generate_picks, select_candidate_pool
from .studio_sync import group_by_studio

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


def _pick_out(pick: LLMPick, item: JellyfinItem | None) -> PickOut:
    return PickOut(
        item_id=pick.jellyfin_item_id,
        title=item.name if item else pick.title,
        year=item.year if item else None,
        type=item.type if item else "",
        overview=item.overview if item else "",
        genres=item.genres if item else [],
        runtime_minutes=item.runtime_minutes if item else None,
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
        picks=[_pick_out(p, items_by_id.get(p.jellyfin_item_id)) for p in picks],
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
            try:
                picks = await generate_picks(
                    llm,
                    history,
                    candidates,
                    picks_count=settings.picks_count,
                    safe_bet_ratio=settings.safe_bet_ratio,
                )
            except ValueError as e:
                # JSON parse / validation failure — surface as 502 so CORS headers
                # stay attached (raw exceptions bypass CORSMiddleware).
                logger.warning("Pick generation failed: %s", e)
                raise HTTPException(502, f"LLM output could not be parsed: {e}")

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


@app.post("/sync-studio-collections", response_model=StudioSyncResponse)
async def sync_studio_collections() -> StudioSyncResponse:
    settings = get_settings()
    allowed = settings.studio_allowlist_set or None
    logger.info(
        "Studio sync started (min_items=%d, allowlist_size=%d)",
        settings.studio_min_items,
        len(allowed) if allowed else 0,
    )
    async with JellyfinClient(settings.jellyfin_url, settings.jellyfin_api_key) as jf:
        items = await jf.get_all_items(settings.jellyfin_user_id)
        logger.info("Fetched %d items for studio grouping", len(items))

        all_groups = Counter(s for item in items for s in item.studio_names if s.strip())
        kept = group_by_studio(items, min_items=settings.studio_min_items, allowed=allowed)
        skipped = sum(1 for s, c in all_groups.items() if s not in kept)
        logger.info("Studios kept=%d skipped=%d", len(kept), skipped)

        entries: list[StudioSyncEntry] = []
        for studio, item_ids in sorted(kept.items(), key=lambda kv: (-len(kv[1]), kv[0])):
            collection_name = f"{settings.studio_collection_prefix}{studio}"
            cid = await jf.get_or_create_collection(collection_name, settings.jellyfin_user_id)
            await jf.set_collection_items(cid, item_ids)
            await _upload_studio_art(jf, settings, studio, cid)
            entries.append(
                StudioSyncEntry(
                    studio=studio, collection_name=collection_name, item_count=len(item_ids)
                )
            )
            logger.info("Synced %s -> %d items", collection_name, len(item_ids))

    return StudioSyncResponse(
        synced_at=datetime.now(timezone.utc).replace(microsecond=0),
        total_items_scanned=len(items),
        studios_synced=len(entries),
        skipped_below_threshold=skipped,
        studios=entries,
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


_ART_EXTS = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg"}


async def _upload_studio_art(
    jf: JellyfinClient, settings: Settings, studio: str, collection_id: str
) -> None:
    """Upload studio-art/{studio}.{png|jpg|jpeg} to the collection if it exists."""
    art_dir = Path(settings.studio_art_dir)
    for ext, mime in _ART_EXTS.items():
        path = art_dir / f"{studio}{ext}"
        if path.is_file():
            try:
                await jf.upload_primary_image(collection_id, path.read_bytes(), mime)
                logger.info("Uploaded art for %s from %s", studio, path.name)
            except httpx.HTTPError as e:
                logger.warning("Art upload failed for %s: %s", studio, e)
            return
    logger.debug("No art file found for %s in %s", studio, art_dir)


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
