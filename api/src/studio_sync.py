from __future__ import annotations

from collections import defaultdict

from .models import JellyfinItem


def group_by_studio(
    items: list[JellyfinItem],
    *,
    min_items: int,
    allowed: set[str] | None = None,
) -> dict[str, list[str]]:
    """Return {studio_name: [item_id, ...]} for studios that pass both filters.

    Filters:
      - if `allowed` is non-empty, only studios in that set are kept
      - studios must have >= min_items items

    Items with multiple studios appear in each studio's bucket. Studio names
    are kept verbatim (preserving Jellyfin's casing).
    """
    by_studio: dict[str, list[str]] = defaultdict(list)
    for item in items:
        for studio in item.studio_names:
            name = studio.strip()
            if not name:
                continue
            if allowed and name not in allowed:
                continue
            by_studio[name].append(item.id)

    return {
        studio: ids
        for studio, ids in by_studio.items()
        if len(ids) >= min_items
    }
