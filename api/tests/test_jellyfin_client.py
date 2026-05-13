import httpx
import pytest
import respx

from src.jellyfin_client import JellyfinClient


@pytest.mark.asyncio
async def test_get_recent_history_parses_items():
    with respx.mock(base_url="http://jellyfin.test") as router:
        router.get("/Users/user-1/Items").mock(
            return_value=httpx.Response(
                200,
                json={
                    "Items": [
                        {
                            "Id": "abc",
                            "Name": "Heat",
                            "Type": "Movie",
                            "ProductionYear": 1995,
                            "Genres": ["Crime", "Drama"],
                            "Overview": "Bank job",
                            "CommunityRating": 8.3,
                            "RunTimeTicks": 102000000000,
                        }
                    ]
                },
            )
        )
        async with JellyfinClient("http://jellyfin.test", "test-key") as jf:
            items = await jf.get_recent_history("user-1")

    assert len(items) == 1
    assert items[0].name == "Heat"
    assert items[0].genres == ["Crime", "Drama"]
    assert items[0].runtime_minutes == 170


@pytest.mark.asyncio
async def test_get_unwatched_library_filters_played():
    with respx.mock(base_url="http://jellyfin.test") as router:
        route = router.get("/Users/user-1/Items").mock(
            return_value=httpx.Response(200, json={"Items": []})
        )
        async with JellyfinClient("http://jellyfin.test", "test-key") as jf:
            await jf.get_unwatched_library("user-1")
        assert route.called
        req = route.calls.last.request
        assert "IsPlayed=false" in str(req.url)


@pytest.mark.asyncio
async def test_get_or_create_collection_returns_existing():
    with respx.mock(base_url="http://jellyfin.test") as router:
        router.get("/Users/user-1/Items").mock(
            return_value=httpx.Response(
                200,
                json={"Items": [{"Id": "coll-1", "Name": "AI Picks", "Type": "BoxSet"}]},
            )
        )
        async with JellyfinClient("http://jellyfin.test", "test-key") as jf:
            cid = await jf.get_or_create_collection("AI Picks", "user-1")
    assert cid == "coll-1"


@pytest.mark.asyncio
async def test_get_or_create_collection_creates_when_missing():
    with respx.mock(base_url="http://jellyfin.test") as router:
        router.get("/Users/user-1/Items").mock(
            return_value=httpx.Response(200, json={"Items": []})
        )
        create = router.post("/Collections").mock(
            return_value=httpx.Response(200, json={"Id": "new-coll"})
        )
        async with JellyfinClient("http://jellyfin.test", "test-key") as jf:
            cid = await jf.get_or_create_collection("AI Picks", "user-1")
        assert create.called
    assert cid == "new-coll"
