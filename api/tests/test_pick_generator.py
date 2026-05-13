import httpx
import pytest
import respx

from src.llm_client import LLMClient
from src.models import JellyfinItem
from src.pick_generator import (
    generate_picks,
    parse_llm_response,
    select_candidate_pool,
)


def _item(item_id: str, name: str, genres: list[str], rating: float | None = None) -> JellyfinItem:
    return JellyfinItem(
        Id=item_id, Name=name, Type="Movie", ProductionYear=2020,
        Genres=genres, Overview=f"{name} overview", CommunityRating=rating,
    )


def test_candidate_pool_prefers_genre_overlap():
    history = [_item("h1", "Heat", ["Crime", "Drama"], 8.3)]
    unwatched = [
        _item("u1", "Rom-Com", ["Romance"], 7.0),
        _item("u2", "Crime Movie", ["Crime"], 7.5),
        _item("u3", "Sci-Fi", ["Sci-Fi"], 8.0),
    ]
    pool = select_candidate_pool(history, unwatched, pool_size=2)
    assert pool[0].id == "u2"  # genre match wins
    assert len(pool) == 2


def test_candidate_pool_no_history_returns_top_n():
    unwatched = [_item(f"u{i}", f"M{i}", [], 0) for i in range(5)]
    pool = select_candidate_pool([], unwatched, pool_size=3)
    assert [p.id for p in pool] == ["u0", "u1", "u2"]


def test_parse_llm_response_strips_markdown_fences():
    raw = '```json\n{"picks":[{"jellyfin_item_id":"a","title":"A","confidence":0.9,"category":"safe_bet","reason":"r"}]}\n```'
    parsed = parse_llm_response(raw)
    assert len(parsed.picks) == 1
    assert parsed.picks[0].category == "safe_bet"


def test_parse_llm_response_extracts_from_preamble():
    raw = 'Sure! Here are your picks:\n{"picks":[{"jellyfin_item_id":"x","title":"X","confidence":0.7,"category":"stretch_pick","reason":"why"}]}\nHope that helps.'
    parsed = parse_llm_response(raw)
    assert parsed.picks[0].jellyfin_item_id == "x"


@pytest.mark.asyncio
async def test_generate_picks_drops_ids_not_in_candidate_pool():
    candidates = [_item("u1", "Real", ["Drama"])]
    history = [_item("h1", "Heat", ["Crime"])]
    llm_body = {
        "choices": [
            {
                "message": {
                    "content": (
                        '{"picks":['
                        '{"jellyfin_item_id":"u1","title":"Real","confidence":0.9,"category":"safe_bet","reason":"r1"},'
                        '{"jellyfin_item_id":"HALLUCINATED","title":"Fake","confidence":0.8,"category":"stretch_pick","reason":"r2"}'
                        "]}"
                    )
                }
            }
        ]
    }
    with respx.mock(base_url="http://llm.test/v1") as router:
        router.post("/chat/completions").mock(return_value=httpx.Response(200, json=llm_body))
        async with LLMClient("http://llm.test/v1", "k", "m") as llm:
            picks = await generate_picks(llm, history, candidates, picks_count=2, safe_bet_ratio=0.7)
    assert len(picks) == 1
    assert picks[0].jellyfin_item_id == "u1"
