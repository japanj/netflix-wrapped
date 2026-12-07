"""SQLite cache for TMDB lookups. A single file, no server needed."""
import json
import sqlite3
import time

from . import config

MISS_TTL = 30 * 24 * 3600  # retry titles TMDB couldn't find after 30 days


def norm(title: str) -> str:
    return " ".join(title.strip().casefold().split())


def _conn() -> sqlite3.Connection:
    config.CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(config.CACHE_PATH)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute(
        """CREATE TABLE IF NOT EXISTS titles (
            key TEXT PRIMARY KEY, tmdb_id INTEGER, matched_title TEXT,
            media_type TEXT, genres TEXT, found INTEGER NOT NULL, fetched_at REAL NOT NULL)"""
    )
    return conn


def get_many(titles: list[str]) -> dict[str, tuple[bool, dict | None]]:
    """Returns {title: (is_cached, info)}. Expired misses count as not cached."""
    out: dict[str, tuple[bool, dict | None]] = {}
    now = time.time()
    with _conn() as conn:
        for t in titles:
            row = conn.execute(
                "SELECT tmdb_id, matched_title, media_type, genres, found, fetched_at "
                "FROM titles WHERE key=?", (norm(t),)
            ).fetchone()
            if row is None:
                out[t] = (False, None)
            elif not row[4]:
                out[t] = (now - row[5] < MISS_TTL, None)
            else:
                out[t] = (True, {"tmdb_id": row[0], "matched_title": row[1],
                                 "media_type": row[2], "genres": json.loads(row[3])})
    return out


def put_many(items: dict[str, dict | None]) -> None:
    now = time.time()
    with _conn() as conn:
        conn.executemany(
            "INSERT OR REPLACE INTO titles VALUES (?,?,?,?,?,?,?)",
            [
                (norm(t), i and i["tmdb_id"], i and i["matched_title"], i and i["media_type"],
                 json.dumps(i["genres"]) if i else "[]", int(i is not None), now)
                for t, i in items.items()
            ],
        )
