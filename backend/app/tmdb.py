"""Step 7 of the notebook: TMDB genre lookup, async + cached."""
import asyncio
import json
import logging

import httpx

from . import cache, config

logger = logging.getLogger(__name__)

_genre_maps: dict[str, dict[int, str]] = {}
_client: httpx.AsyncClient | None = None
_inflight: dict[str, asyncio.Task[dict | None]] = {}
_MAX_RETRIES = 2


def _headers() -> dict:
    if not config.TMDB_API_KEY:
        raise RuntimeError("TMDB_API_KEY is not set")
    return {"Authorization": f"Bearer {config.TMDB_API_KEY}", "accept": "application/json"}


def _get_client() -> httpx.AsyncClient:
    global _client
    headers = _headers()
    if _client is None or _client.is_closed:
        _client = httpx.AsyncClient(headers=headers, timeout=15)
    return _client


async def close_client() -> None:
    global _client
    if _client is not None and not _client.is_closed:
        await _client.aclose()
        _client = None


async def _get_json(client: httpx.AsyncClient, url: str, params: dict) -> dict:
    for attempt in range(_MAX_RETRIES + 1):
        try:
            r = await client.get(url, params=params)
        except (httpx.TimeoutException, httpx.TransportError):
            if attempt >= _MAX_RETRIES:
                raise
            await asyncio.sleep(0.5 * (attempt + 1))
            continue

        if r.status_code == 429 or r.status_code >= 500:
            if attempt >= _MAX_RETRIES:
                r.raise_for_status()
            retry_after = r.headers.get("Retry-After", "")
            delay = min(float(retry_after), 5.0) if retry_after.isdigit() else 0.5 * (attempt + 1)
            await asyncio.sleep(delay)
            continue

        r.raise_for_status()
        return r.json()
    raise RuntimeError("Unreachable retry loop")


async def _get_genres(client: httpx.AsyncClient, media_type: str) -> dict[int, str]:
    if media_type not in _genre_maps:
        data = await _get_json(
            client,
            f"{config.TMDB_BASE_URL}/genre/{media_type}/list",
            {"language": "en-US"},
        )
        _genre_maps[media_type] = {g["id"]: g["name"] for g in data["genres"]}
    return _genre_maps[media_type]


async def _search_multi(client: httpx.AsyncClient, query: str) -> list[dict]:
    data = await _get_json(
        client,
        f"{config.TMDB_BASE_URL}/search/multi",
        {"query": query, "include_adult": False, "language": "en-US"},
    )
    return [i for i in data["results"] if i["media_type"] in ("movie", "tv")]


def _pick_result(results: list[dict], query: str, prefer_tv: bool = False) -> dict | None:
    if not results:
        return None
    norm = query.strip().casefold()
    tv = [i for i in results if i["media_type"] == "tv"] if prefer_tv else []
    for pool in (tv, results):
        exact = [i for i in pool if i.get("title", i.get("name", "")).strip().casefold() == norm]
        if exact:
            return exact[0]
    return tv[0] if tv else results[0]


async def _search(client: httpx.AsyncClient, title: str) -> dict | None:
    results = await _search_multi(client, title)
    if results:
        return _pick_result(results, title)
    if ":" in title:
        prefix = title.split(":", 1)[0].strip()
        if prefix and prefix.casefold() != title.strip().casefold():
            # Netflix formats single-episode watches as "Show: Episode Title", which /search/multi misses.
            fallback_results = await _search_multi(client, prefix)
            return _pick_result(fallback_results, prefix, prefer_tv=True)
    return None


async def _lookup(client, title: str) -> dict | None:
    result = await _search(client, title)
    if result is None:
        return None
    mt = result["media_type"]
    lookup = await _get_genres(client, mt)
    return {
        "tmdb_id": result["id"],
        "matched_title": result.get("title", result.get("name")),
        "media_type": mt,
        "genres": [lookup[g] for g in result.get("genre_ids", []) if g in lookup],
    }


def _load_overrides() -> dict:
    if config.OVERRIDES_PATH.exists():
        raw = json.loads(config.OVERRIDES_PATH.read_text())
        return {cache.norm(k): v for k, v in raw.items() if not k.startswith("_")}
    return {}


async def _lookup_singleflight(
    sem: asyncio.Semaphore, client: httpx.AsyncClient, key: str, query: str
) -> dict | None:
    task = _inflight.get(key)
    if task is None:
        async def _run() -> dict | None:
            async with sem:
                return await _lookup(client, query)

        task = asyncio.create_task(_run())
        _inflight[key] = task
        try:
            return await asyncio.shield(task)
        finally:
            if _inflight.get(key) is task:
                _inflight.pop(key, None)
    return await asyncio.shield(task)


async def get_title_info(titles: list[str]) -> dict[str, dict | None]:
    """Priority: manual override > SQLite cache > TMDB API (then cached)."""
    overrides = _load_overrides()
    canon: dict[str, str] = {}
    for t in titles:
        canon.setdefault(cache.norm(t), t)
    unique = list(canon.values())
    cached = await cache.get_many(unique)

    result: dict[str, dict | None] = {}
    todo: list[str] = []
    for t in unique:
        ov = overrides.get(cache.norm(t))
        if ov and "genres" in ov:
            result[t] = {"tmdb_id": None, "matched_title": t,
                         "media_type": ov.get("media_type"), "genres": ov["genres"]}
        elif cached[t][0]:
            result[t] = cached[t][1]
        else:
            todo.append(t)
    if len(todo) > config.MAX_NEW_LOOKUPS:
        skipped, todo = todo[config.MAX_NEW_LOOKUPS:], todo[:config.MAX_NEW_LOOKUPS]
        result.update({t: None for t in skipped})  # not cached; retried on a later request
    if todo:
        sem = asyncio.Semaphore(config.TMDB_CONCURRENCY)
        client = _get_client()
        await _get_genres(client, "movie")  # prefetch so tasks don't race
        await _get_genres(client, "tv")

        async def one(t: str) -> tuple[str, dict | None]:
            k = cache.norm(t)
            query = (overrides.get(k) or {}).get("query", t)
            return t, await _lookup_singleflight(sem, client, k, query)

        outcomes = await asyncio.gather(*(one(t) for t in todo), return_exceptions=True)
        fetched: dict[str, dict | None] = {}
        errors: list[Exception] = []
        for t, out in zip(todo, outcomes):
            if isinstance(out, Exception):
                errors.append(out)
                result[t] = None  # transient failure: do not cache as a miss
            else:
                fetched[out[0]] = out[1]

        if fetched:
            await cache.put_many(fetched)
            result.update(fetched)
        elif errors:
            raise errors[0]

        if errors:
            logger.warning("Partial TMDB lookup failures (%d/%d): %s", len(errors), len(todo), errors[0])

    return {t: result[canon[cache.norm(t)]] for t in titles}
