from __future__ import annotations

import json
import re
from collections import Counter
from datetime import datetime

from pydantic import ValidationError

from .llm_client import LLMClient
from .models import JellyfinItem, LLMPick, LLMResponse


SYSTEM_PROMPT = """\
You are a thoughtful film and TV curator helping a single user pick what to watch next from their personal Jellyfin library.

You receive: (a) their recent watch history and (b) a candidate pool of unwatched items.
You must select picks from the candidate pool ONLY — never invent titles, never recommend items not in the pool.

For each pick, give a short reason (one sentence, max 180 characters) that references something specific from the user's actual viewing — pacing, genre, theme, era, director, mood — not generic phrases like "you'll love it".

Mix of categories:
- ~70% safe_bet: high confidence based on clear patterns in their history
- ~30% stretch_pick: tonal or thematic cousins they probably wouldn't have queued themselves

Respond with a JSON object matching exactly:
{
  "picks": [
    {
      "jellyfin_item_id": "<item_id from the candidate pool>",
      "title": "<title>",
      "confidence": <0.0-1.0>,
      "category": "safe_bet" | "stretch_pick",
      "reason": "<1-2 sentences>"
    }
  ]
}

Output JSON only — no preamble, no markdown fences."""


def _format_history(items: list[JellyfinItem], limit: int = 30) -> str:
    lines = []
    for it in items[:limit]:
        year = f" ({it.year})" if it.year else ""
        genres = ", ".join(it.genres[:3]) if it.genres else ""
        rating = f" ★{it.community_rating:.1f}" if it.community_rating else ""
        lines.append(f"- {it.name}{year} [{genres}]{rating}")
    return "\n".join(lines)


def _format_candidates(items: list[JellyfinItem]) -> str:
    lines = []
    for it in items:
        year = f" ({it.year})" if it.year else ""
        genres = ", ".join(it.genres[:3]) if it.genres else ""
        overview = (it.overview or "")[:180].replace("\n", " ")
        lines.append(f"- id={it.id} | {it.name}{year} [{genres}] — {overview}")
    return "\n".join(lines)


def select_candidate_pool(
    history: list[JellyfinItem],
    unwatched: list[JellyfinItem],
    pool_size: int,
) -> list[JellyfinItem]:
    """Pick a candidate subset of the unwatched library to send to the LLM.

    Strategy: score each unwatched item by genre overlap with recent history, then
    take the top N. Ties broken by date_created descending (already the input order).
    """
    if not history:
        return unwatched[:pool_size]

    genre_weights: Counter[str] = Counter()
    for h in history:
        for g in h.genres:
            genre_weights[g] += 1

    def score(item: JellyfinItem) -> tuple[int, float]:
        genre_score = sum(genre_weights.get(g, 0) for g in item.genres)
        rating_score = item.community_rating or 0.0
        return (genre_score, rating_score)

    ranked = sorted(unwatched, key=score, reverse=True)
    return ranked[:pool_size]


_JSON_OBJECT_RE = re.compile(r"\{.*\}", re.DOTALL)


def _extract_json(raw: str) -> str:
    """Pull the first {...} block out of a possibly-wrapped LLM response."""
    raw = raw.strip()
    if raw.startswith("```"):
        raw = raw.strip("`")
        if raw.lower().startswith("json"):
            raw = raw[4:]
        raw = raw.strip()
    m = _JSON_OBJECT_RE.search(raw)
    return m.group(0) if m else raw


def parse_llm_response(raw: str) -> LLMResponse:
    cleaned = _extract_json(raw)
    data = json.loads(cleaned)
    return LLMResponse(**data)


async def generate_picks(
    llm: LLMClient,
    history: list[JellyfinItem],
    candidates: list[JellyfinItem],
    *,
    picks_count: int,
    safe_bet_ratio: float,
) -> list[LLMPick]:
    safe_n = round(picks_count * safe_bet_ratio)
    stretch_n = picks_count - safe_n

    user_prompt = f"""\
USER WATCH HISTORY (last 60 days, most recent first):
{_format_history(history)}

CANDIDATE POOL ({len(candidates)} unwatched items):
{_format_candidates(candidates)}

Select exactly {picks_count} picks: {safe_n} safe_bet and {stretch_n} stretch_pick.
Use only ids from the candidate pool. Today is {datetime.now().date().isoformat()}."""

    raw = await llm.chat_json(SYSTEM_PROMPT, user_prompt)

    try:
        parsed = parse_llm_response(raw)
    except (json.JSONDecodeError, ValidationError) as e:
        raise ValueError(f"LLM returned unparseable JSON: {e}\n---\n{raw[:500]}")

    valid_ids = {c.id for c in candidates}
    accepted = [p for p in parsed.picks if p.jellyfin_item_id in valid_ids]
    rejected = [p for p in parsed.picks if p.jellyfin_item_id not in valid_ids]
    if rejected:
        import logging
        logging.getLogger("ai-picks").warning(
            "Dropped %d picks with out-of-pool ids: %s",
            len(rejected),
            [(p.title, p.jellyfin_item_id) for p in rejected],
        )
    return accepted
