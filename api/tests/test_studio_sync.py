from src.models import JellyfinItem
from src.studio_sync import group_by_studio


def _item(item_id: str, studios: list[str]) -> JellyfinItem:
    return JellyfinItem(
        Id=item_id,
        Name=f"item-{item_id}",
        Type="Movie",
        Studios=[{"Name": s} for s in studios],
    )


def test_group_by_studio_filters_below_threshold():
    items = [
        _item("a1", ["A24"]),
        _item("a2", ["A24"]),
        _item("a3", ["A24"]),
        _item("a4", ["A24"]),
        _item("a5", ["A24"]),
        _item("h1", ["HBO"]),
        _item("h2", ["HBO"]),
        _item("s1", ["Solo Studio"]),
    ]
    out = group_by_studio(items, min_items=5)
    assert set(out.keys()) == {"A24"}
    assert sorted(out["A24"]) == ["a1", "a2", "a3", "a4", "a5"]


def test_group_by_studio_handles_multiple_studios_per_item():
    items = [
        _item("x1", ["Marvel Studios", "Disney"]),
        _item("x2", ["Marvel Studios", "Disney"]),
        _item("x3", ["Disney"]),
    ]
    out = group_by_studio(items, min_items=2)
    assert set(out.keys()) == {"Marvel Studios", "Disney"}
    assert sorted(out["Marvel Studios"]) == ["x1", "x2"]
    assert sorted(out["Disney"]) == ["x1", "x2", "x3"]


def test_group_by_studio_ignores_blank_studio_names():
    items = [
        _item("a", ["", "  "]),
        _item("b", [""]),
        _item("c", ["Real Studio"]),
    ]
    out = group_by_studio(items, min_items=1)
    assert set(out.keys()) == {"Real Studio"}


def test_group_by_studio_strips_whitespace():
    items = [
        _item("a", ["  HBO  "]),
        _item("b", ["HBO"]),
    ]
    out = group_by_studio(items, min_items=2)
    assert "HBO" in out
    assert sorted(out["HBO"]) == ["a", "b"]


def test_group_by_studio_allowlist_filters_to_listed():
    items = [
        _item("w1", ["Warner Bros. Pictures"]),
        _item("w2", ["Warner Bros. Pictures"]),
        _item("r1", ["RatPac Entertainment"]),
        _item("r2", ["RatPac Entertainment"]),
        _item("r3", ["RatPac Entertainment"]),
    ]
    allowed = {"Warner Bros. Pictures", "A24"}
    out = group_by_studio(items, min_items=2, allowed=allowed)
    assert set(out.keys()) == {"Warner Bros. Pictures"}


def test_group_by_studio_allowlist_none_keeps_old_behavior():
    items = [
        _item("a1", ["A24"]),
        _item("a2", ["A24"]),
    ]
    out = group_by_studio(items, min_items=2, allowed=None)
    assert "A24" in out
