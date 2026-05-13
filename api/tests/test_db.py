import tempfile
from pathlib import Path

from src import db
from src.models import LLMPick


def test_save_and_get_latest_batch_roundtrip():
    with tempfile.TemporaryDirectory() as tmp:
        path = str(Path(tmp) / "picks.db")
        db.init_db(path)

        picks = [
            LLMPick(jellyfin_item_id="a", title="A", confidence=0.9, category="safe_bet", reason="r1"),
            LLMPick(jellyfin_item_id="b", title="B", confidence=0.6, category="stretch_pick", reason="r2"),
        ]
        batch_id, ts = db.save_batch(path, user_id="u", model="gemma4-e4b", picks=picks)
        assert batch_id > 0

        latest = db.get_latest_batch(path, "u")
        assert latest is not None
        got_id, got_ts, got_model, got_picks = latest
        assert got_id == batch_id
        assert got_model == "gemma4-e4b"
        assert [p.jellyfin_item_id for p in got_picks] == ["a", "b"]
        assert got_picks[1].category == "stretch_pick"


def test_get_latest_batch_returns_none_when_empty():
    with tempfile.TemporaryDirectory() as tmp:
        path = str(Path(tmp) / "picks.db")
        db.init_db(path)
        assert db.get_latest_batch(path, "u") is None
        assert db.get_latest_batch_at(path, "u") is None
        assert db.get_blacklist(path, "u") == set()
