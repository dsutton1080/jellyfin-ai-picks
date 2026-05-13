from __future__ import annotations

import httpx

from .models import JellyfinItem


ITEM_FIELDS = "Genres,Overview,CommunityRating,RunTimeTicks,ProductionYear,DateCreated,UserData,Studios"


class JellyfinClient:
    def __init__(self, base_url: str, api_key: str, *, timeout: float = 30.0):
        self.base_url = base_url.rstrip("/")
        self._headers = {"X-Emby-Token": api_key, "Accept": "application/json"}
        self._client = httpx.AsyncClient(
            base_url=self.base_url, headers=self._headers, timeout=timeout
        )

    async def aclose(self) -> None:
        await self._client.aclose()

    async def __aenter__(self) -> JellyfinClient:
        return self

    async def __aexit__(self, *_exc) -> None:
        await self.aclose()

    async def ping(self) -> bool:
        try:
            r = await self._client.get("/System/Info/Public", timeout=5.0)
            return r.status_code == 200
        except httpx.HTTPError:
            return False

    async def get_recent_history(
        self, user_id: str, *, days: int = 60, limit: int = 200
    ) -> list[JellyfinItem]:
        """Return items the user has played, most-recent first.

        Jellyfin's UserData has DatePlayed but the /Items endpoint won't filter by it
        directly across all libraries — we use SortBy=DatePlayed,Descending + IsPlayed
        and rely on Jellyfin to give us recent plays at the top.
        """
        params = {
            "IncludeItemTypes": "Movie,Episode,Series",
            "Recursive": "true",
            "SortBy": "DatePlayed",
            "SortOrder": "Descending",
            "Filters": "IsPlayed",
            "Limit": str(limit),
            "Fields": ITEM_FIELDS,
        }
        r = await self._client.get(f"/Users/{user_id}/Items", params=params)
        r.raise_for_status()
        items = r.json().get("Items", [])
        return [JellyfinItem(**i) for i in items]

    async def get_unwatched_library(
        self, user_id: str, *, limit: int = 500
    ) -> list[JellyfinItem]:
        """Return items the user has not played.

        Jellyfin's `IsPlayed=false` / `Filters=IsUnplayed` filters leak fully-watched
        Series (server-side quirk — see UserData.Played returning true on items the
        filter passes through). We post-filter on UserData.Played to be authoritative.
        """
        params = {
            "IncludeItemTypes": "Movie,Series",
            "Recursive": "true",
            "IsPlayed": "false",
            "SortBy": "DateCreated",
            "SortOrder": "Descending",
            "Limit": str(limit),
            "Fields": ITEM_FIELDS,
        }
        r = await self._client.get(f"/Users/{user_id}/Items", params=params)
        r.raise_for_status()
        raw_items = r.json().get("Items", [])
        return [
            JellyfinItem(**i)
            for i in raw_items
            if not (i.get("UserData") or {}).get("Played")
        ]

    async def get_all_items(
        self,
        user_id: str,
        *,
        include_types: str = "Movie,Series",
        page_size: int = 500,
    ) -> list[JellyfinItem]:
        """Fetch every Movie/Series in the user's libraries, paginated by StartIndex."""
        items: list[JellyfinItem] = []
        start = 0
        while True:
            params = {
                "IncludeItemTypes": include_types,
                "Recursive": "true",
                "SortBy": "SortName",
                "SortOrder": "Ascending",
                "Limit": str(page_size),
                "StartIndex": str(start),
                "Fields": ITEM_FIELDS,
            }
            r = await self._client.get(f"/Users/{user_id}/Items", params=params)
            r.raise_for_status()
            payload = r.json()
            page = payload.get("Items", [])
            items.extend(JellyfinItem(**i) for i in page)
            total = payload.get("TotalRecordCount", len(items))
            start += len(page)
            if len(page) == 0 or start >= total:
                break
        return items

    async def get_or_create_collection(self, name: str, user_id: str) -> str:
        """Return the BoxSet (Collection) ID for `name`, creating it if missing."""
        # Search for an existing collection with this name
        params = {
            "IncludeItemTypes": "BoxSet",
            "Recursive": "true",
            "SearchTerm": name,
            "Fields": "Name",
        }
        r = await self._client.get(f"/Users/{user_id}/Items", params=params)
        r.raise_for_status()
        for item in r.json().get("Items", []):
            if item.get("Name") == name and item.get("Type") == "BoxSet":
                return item["Id"]

        # Not found — create
        r = await self._client.post(
            "/Collections", params={"Name": name, "IsLocked": "false"}
        )
        r.raise_for_status()
        return r.json()["Id"]

    async def upload_primary_image(
        self, item_id: str, image_bytes: bytes, content_type: str = "image/png"
    ) -> None:
        """Upload a Primary image to a Jellyfin item (movie, series, BoxSet, etc.).

        Jellyfin expects a base64-encoded body with image/* Content-Type. Calling
        this on an item that already has a Primary image replaces it.
        """
        import base64

        body = base64.b64encode(image_bytes)
        r = await self._client.post(
            f"/Items/{item_id}/Images/Primary",
            content=body,
            headers={"Content-Type": content_type},
        )
        r.raise_for_status()

    async def set_collection_items(self, collection_id: str, item_ids: list[str]) -> None:
        """Replace the collection's items with the given list.

        Jellyfin doesn't have a single 'replace items' call, so we fetch the current
        items, remove them, then add the new ones.
        """
        # 1. Get current children to remove
        r = await self._client.get(
            "/Items",
            params={"ParentId": collection_id, "Fields": "Id"},
        )
        r.raise_for_status()
        current = [i["Id"] for i in r.json().get("Items", [])]

        if current:
            await self._client.delete(
                f"/Collections/{collection_id}/Items",
                params={"Ids": ",".join(current)},
            )

        if item_ids:
            await self._client.post(
                f"/Collections/{collection_id}/Items",
                params={"Ids": ",".join(item_ids)},
            )
