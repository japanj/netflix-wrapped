"""Cache for TMDB lookups: Turso (hosted SQLite) when TURSO_URL is set. Otherwise, switch to local SQLite."""
import asyncio
from collections import OrderedDict
import json
import sqlite3
import time

import httpx

from . import config

MISS_TTL = 7 * 24 * 3600  # retry misses daily; TMDB search results and matching can change
CHUNK = 100
WRITE_BATCH = 50

SCHEMA = """CREATE TABLE IF NOT EXISTS titles (
    key TEXT PRIMARY KEY, tmdb_id INTEGER, matched_title TEXT,
    media_type TEXT, genres TEXT, found INTEGER NOT NULL, fetched_at REAL NOT NULL)"""

_client: httpx.AsyncClient | None = None
_schema_lock = asyncio.Lock()
_schema_ready = False
# Bounded hot cache keyed by (backend_namespace, normalized_title) -> (found, info, fetched_at)
_mem_cache: OrderedDict[tuple[str, str], tuple[bool, dict | None, float]] = OrderedDict() # LRU Cache

def _namespace() -> str:
    return config.TURSO_URL or str(config.CACHE_PATH)

def _mem_get(ns: str, key: str, now: float) -> tuple[bool, dict | None] | None:
    if config.CACHE_MEMORY_SIZE <= 0:
        return None
    entry = _mem_cache.get((ns, key))
    if entry is None:
        return None
    found, info, fetched_at = entry
    if not found and now - fetched_at >= MISS_TTL:
        _mem_cache.pop((ns, key), None)
        return None
    _mem_cache.move_to_end((ns, key))
    return (True, info) if found else (True, None)

def _mem_put(ns: str, key: str, found: bool, info: dict | None, fetched_at: float) -> None:
    if config.CACHE_MEMORY_SIZE <= 0:
        return
    ck = (ns, key)
    _mem_cache[ck] = (found, info, fetched_at)
    _mem_cache.move_to_end(ck)
    while len(_mem_cache) > config.CACHE_MEMORY_SIZE:
        _mem_cache.popitem(last=False)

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
    """Clean up title of movies/shows"""
    return " ".join(title.strip().casefold().split())

async def _run(stmts: list[tuple[str, list]]) -> list[list[list]]:
    if config.TURSO_URL:
        return await _run_turso(stmts)
    return await asyncio.to_thread(_run_sqlite, stmts)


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
    now = time.time()
    ns = _namespace()

    out: dict[str, tuple[bool, dict | None]] = {}
    missing_keys: list[str] = []
    seen_missing: set[str] = set()
    mem_hits: dict[str, tuple[bool, dict | None]] = {}

    for k in keys.values():
        if k in mem_hits or k in seen_missing:
            continue
        hit = _mem_get(ns, k, now)
        if hit is not None:
            mem_hits[k] = hit
        else:
            seen_missing.add(k)
            missing_keys.append(k)

    stmts = [
        (  # only "?" placeholders are interpolated, never user text
            "SELECT key, tmdb_id, matched_title, media_type, genres, found, fetched_at "
            f"FROM titles WHERE key IN ({','.join('?' * len(part))})",
            part,
        )
        for part in (missing_keys[n : n + CHUNK] for n in range(0, len(missing_keys), CHUNK))
    ]
    rows = {r[0]: r for res in (await _run(stmts) if stmts else []) for r in res}

    for t, k in keys.items():
        if k in mem_hits:
            out[t] = mem_hits[k]
            continue
        row = rows.get(k)
        if row is None:
            out[t] = (False, None)
        elif not row[5]:
            fresh = now - row[6] < MISS_TTL
            if fresh:
                _mem_put(ns, k, False, None, row[6])
            out[t] = (fresh, None)
        else:
            info = {
                "tmdb_id": row[1],
                "matched_title": row[2],
                "media_type": row[3],
                "genres": json.loads(row[4]),
            }
            _mem_put(ns, k, True, info, row[6])
            out[t] = (True, info)
    return out


async def put_many(items: dict[str, dict | None]) -> None:
    if not items:
        return
    now = time.time()
    ns = _namespace()
    deduped: dict[str, dict | None] = {}
    for t, info in items.items():
        deduped[norm(t)] = info

    entries = list(deduped.items())
    for k, info in entries:
        _mem_put(ns, k, info is not None, info, now)

    stmts: list[tuple[str, list]] = []
    for n in range(0, len(entries), WRITE_BATCH):
        part = entries[n : n + WRITE_BATCH]
        placeholders = ",".join(["(?,?,?,?,?,?,?)"] * len(part))
        args: list = []
        for k, info in part:
            args.extend([
                k,
                info and info["tmdb_id"],
                info and info["matched_title"],
                info and info["media_type"],
                json.dumps(info["genres"]) if info else "[]",
                int(info is not None),
                now,
            ])
        sql = (
            "INSERT INTO titles (key, tmdb_id, matched_title, media_type, genres, found, fetched_at) "
            f"VALUES {placeholders} "
            "ON CONFLICT(key) DO UPDATE SET "
            "tmdb_id=excluded.tmdb_id, matched_title=excluded.matched_title, "
            "media_type=excluded.media_type, genres=excluded.genres, "
            "found=excluded.found, fetched_at=excluded.fetched_at"
        )
        stmts.append((sql, args))

    for n in range(0, len(stmts), 10):
        await _run(stmts[n : n + 10])
