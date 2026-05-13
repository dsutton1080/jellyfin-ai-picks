from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator

from .models import LLMPick


SCHEMA = """
CREATE TABLE IF NOT EXISTS pick_batches (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    generated_at TEXT NOT NULL,
    model TEXT NOT NULL,
    user_id TEXT NOT NULL,
    pick_count INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS picks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    batch_id INTEGER NOT NULL REFERENCES pick_batches(id) ON DELETE CASCADE,
    item_id TEXT NOT NULL,
    title TEXT NOT NULL,
    confidence REAL NOT NULL,
    category TEXT NOT NULL,
    reason TEXT NOT NULL,
    position INTEGER NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_picks_batch ON picks(batch_id);

CREATE TABLE IF NOT EXISTS blacklist (
    user_id TEXT NOT NULL,
    item_id TEXT NOT NULL,
    added_at TEXT NOT NULL,
    PRIMARY KEY (user_id, item_id)
);
"""


def init_db(db_path: str) -> None:
    Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    with _connect(db_path) as conn:
        conn.executescript(SCHEMA)
        conn.commit()


@contextmanager
def _connect(db_path: str) -> Iterator[sqlite3.Connection]:
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        yield conn
    finally:
        conn.close()


def save_batch(
    db_path: str,
    *,
    user_id: str,
    model: str,
    picks: list[LLMPick],
) -> tuple[int, datetime]:
    now = datetime.now(timezone.utc).replace(microsecond=0)
    with _connect(db_path) as conn:
        cur = conn.execute(
            "INSERT INTO pick_batches (generated_at, model, user_id, pick_count) VALUES (?, ?, ?, ?)",
            (now.isoformat(), model, user_id, len(picks)),
        )
        batch_id = cur.lastrowid
        conn.executemany(
            """INSERT INTO picks
               (batch_id, item_id, title, confidence, category, reason, position)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            [
                (batch_id, p.jellyfin_item_id, p.title, p.confidence, p.category, p.reason, i)
                for i, p in enumerate(picks)
            ],
        )
        conn.commit()
    assert batch_id is not None
    return batch_id, now


def get_latest_batch(db_path: str, user_id: str) -> tuple[int, datetime, str, list[LLMPick]] | None:
    with _connect(db_path) as conn:
        batch = conn.execute(
            "SELECT id, generated_at, model FROM pick_batches WHERE user_id = ? ORDER BY id DESC LIMIT 1",
            (user_id,),
        ).fetchone()
        if not batch:
            return None
        rows = conn.execute(
            "SELECT item_id, title, confidence, category, reason FROM picks WHERE batch_id = ? ORDER BY position",
            (batch["id"],),
        ).fetchall()

    picks = [
        LLMPick(
            jellyfin_item_id=r["item_id"],
            title=r["title"],
            confidence=r["confidence"],
            category=r["category"],
            reason=r["reason"],
        )
        for r in rows
    ]
    return batch["id"], datetime.fromisoformat(batch["generated_at"]), batch["model"], picks


def get_latest_batch_at(db_path: str, user_id: str) -> datetime | None:
    with _connect(db_path) as conn:
        row = conn.execute(
            "SELECT generated_at FROM pick_batches WHERE user_id = ? ORDER BY id DESC LIMIT 1",
            (user_id,),
        ).fetchone()
    return datetime.fromisoformat(row["generated_at"]) if row else None


def get_blacklist(db_path: str, user_id: str) -> set[str]:
    with _connect(db_path) as conn:
        rows = conn.execute(
            "SELECT item_id FROM blacklist WHERE user_id = ?", (user_id,)
        ).fetchall()
    return {r["item_id"] for r in rows}
