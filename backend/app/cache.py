"""Cache for TMDB lookups: Turso (hosted SQLite) when TURSO_URL is set, local SQLite otherwise."""
import json
import sqlite3
import time
import asyncio
import httpx

from . import config

MISS_TTL = 30 * 24 * 3600  # retry titles TMDB couldn't find after 30 days
CHUNK = 100

SCHEMA = """CREATE TABLE IF NOT EXISTS titles (
    key TEXT PRIMARY KEY, tmdb_id INTEGER, matched_title TEXT,
    media_type TEXT, genres TEXT, found INTEGER NOT NULL, fetched_at REAL NOT NULL)"""

_client: httpx.AsyncClient | None = None
_schema_lock = asyncio.Lock()
_schema_ready = False

def _get_client() -> httpx.AsyncClient:
    global _client
    if _client is None or _client.is_closed:
        _client = httpx.AsyncClient(
            base_url=config.TURSO_URL,
            headers={"Authorization": f"Bearer {config.TURSO_TOKEN}"},
            timeout=15,
        )
    return _client

async def close_client() -> None:
    global _client
    if _client is not None and not _client.is_closed:
        await _client.aclose()
        _client = None

def norm(title: str) -> str:
    return " ".join(title.strip().casefold().split())

async def _run(stmts: list[tuple[str, list]]) -> list[list[list]]:
    if config.TURSO_URL:
        return await _run_turso(stmts)
    return _run_sqlite(stmts)  # local dev fallback (or wrap in asyncio.to_thread)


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

async def _post(stmts):
    reqs = [
        {"type": "execute", "stmt": {"sql": sql, "args": [_arg(a) for a in args]}}
        for sql, args in stmts
    ] + [{"type": "close"}]
    r = await _get_client().post("/v2/pipeline", json={"requests": reqs})
    r.raise_for_status()
    out = []
    for res in r.json()["results"][: len(stmts)]:
        if res["type"] == "error":
            raise RuntimeError(res["error"]["message"])
        out.append([[_val(c) for c in row] for row in res["response"]["result"]["rows"]])
    return out

async def _run_turso(stmts):
    global _schema_ready
    if not _schema_ready:
        # Prevents two concurrent cold-start requests from racing on CREATE TABLE
        async with _schema_lock:
            if not _schema_ready:
                await _post([(SCHEMA, [])])
                _schema_ready = True
    return await _post(stmts)


async def get_many(titles: list[str]) -> dict[str, tuple[bool, dict | None]]:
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
    rows = {r[0]: r for res in (await _run(stmts) if stmts else []) for r in res}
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


async def put_many(items: dict[str, dict | None]) -> None:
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
        await _run(stmts[n : n + 200])