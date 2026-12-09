"""Cache for TMDB lookups: Turso (hosted SQLite) when TURSO_URL is set, local SQLite otherwise."""
import json
import sqlite3
import time

import httpx

from . import config

MISS_TTL = 30 * 24 * 3600  # retry titles TMDB couldn't find after 30 days
CHUNK = 100

SCHEMA = """CREATE TABLE IF NOT EXISTS titles (
    key TEXT PRIMARY KEY, tmdb_id INTEGER, matched_title TEXT,
    media_type TEXT, genres TEXT, found INTEGER NOT NULL, fetched_at REAL NOT NULL)"""


def norm(title: str) -> str:
    return " ".join(title.strip().casefold().split())


def _run(stmts: list[tuple[str, list]]) -> list[list[list]]:
    """Run (sql, args) statements, return the rows of each."""
    return _run_turso(stmts) if config.TURSO_URL else _run_sqlite(stmts)


def _run_sqlite(stmts):
    config.CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(config.CACHE_PATH)
    try:
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute(SCHEMA)
        out = [conn.execute(sql, args).fetchall() for sql, args in stmts]
        conn.commit()
        return out
    finally:
        conn.close()


_schema_ready = False


def _arg(v):
    if v is None:
        return {"type": "null"}
    if isinstance(v, int):
        return {"type": "integer", "value": str(v)}
    if isinstance(v, float):
        return {"type": "float", "value": v}
    return {"type": "text", "value": str(v)}


def _val(c):
    t = c["type"]
    if t == "null":
        return None
    if t == "integer":
        return int(c["value"])
    if t == "float":
        return float(c["value"])
    return c["value"]


def _post(stmts):
    reqs = [
        {"type": "execute", "stmt": {"sql": sql, "args": [_arg(a) for a in args]}}
        for sql, args in stmts
    ] + [{"type": "close"}]
    r = httpx.post(
        f"{config.TURSO_URL}/v2/pipeline",
        headers={"Authorization": f"Bearer {config.TURSO_TOKEN}"},
        json={"requests": reqs},
        timeout=15,
    )
    r.raise_for_status()
    out = []
    for res in r.json()["results"][: len(stmts)]:
        if res["type"] == "error":
            raise RuntimeError(res["error"]["message"])
        out.append([[_val(c) for c in row] for row in res["response"]["result"]["rows"]])
    return out


def _run_turso(stmts):
    global _schema_ready
    if not _schema_ready:
        _post([(SCHEMA, [])])
        _schema_ready = True
    return _post(stmts)


def get_many(titles: list[str]) -> dict[str, tuple[bool, dict | None]]:
    """Returns {title: (is_cached, info)}. Expired misses count as not cached."""
    keys = {t: norm(t) for t in titles}
    uniq = list(dict.fromkeys(keys.values()))
    stmts = [
        (  # only "?" placeholders are interpolated, never user text
            "SELECT key, tmdb_id, matched_title, media_type, genres, found, fetched_at "
            f"FROM titles WHERE key IN ({','.join('?' * len(part))})",
            part,
        )
        for part in (uniq[n : n + CHUNK] for n in range(0, len(uniq), CHUNK))
    ]
    rows = {r[0]: r for res in (_run(stmts) if stmts else []) for r in res}
    now = time.time()
    out: dict[str, tuple[bool, dict | None]] = {}
    for t, k in keys.items():
        row = rows.get(k)
        if row is None:
            out[t] = (False, None)
        elif not row[5]:
            out[t] = (now - row[6] < MISS_TTL, None)
        else:
            out[t] = (True, {"tmdb_id": row[1], "matched_title": row[2],
                             "media_type": row[3], "genres": json.loads(row[4])})
    return out


def put_many(items: dict[str, dict | None]) -> None:
    now = time.time()
    stmts = [
        (
            "INSERT OR REPLACE INTO titles VALUES (?,?,?,?,?,?,?)",
            [norm(t), info and info["tmdb_id"], info and info["matched_title"],
             info and info["media_type"], json.dumps(info["genres"]) if info else "[]",
             int(info is not None), now],
        )
        for t, info in items.items()
    ]
    for n in range(0, len(stmts), 200):
        _run(stmts[n : n + 200])