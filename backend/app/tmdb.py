"""Step 7 of the notebook: TMDB genre lookup, async + cached."""
import asyncio
import json

import httpx

from . import cache, config

_genre_maps: dict[str, dict[int, str]] = {}


def _headers() -> dict:
    if not config.TMDB_API_KEY:
        raise RuntimeError("TMDB_API_KEY is not set")
    return {"Authorization": f"Bearer {config.TMDB_API_KEY}", "accept": "application/json"}


async def _get_genres(client: httpx.AsyncClient, media_type: str) -> dict[int, str]:
    if media_type not in _genre_maps:
        r = await client.get(
            f"{config.TMDB_BASE_URL}/genre/{media_type}/list", params={"language": "en-US"}
        )
        r.raise_for_status()
        _genre_maps[media_type] = {g["id"]: g["name"] for g in r.json()["genres"]}
    return _genre_maps[media_type]


async def _search(client: httpx.AsyncClient, title: str) -> dict | None:
    r = await client.get(
        f"{config.TMDB_BASE_URL}/search/multi",
        params={"query": title, "include_adult": False, "language": "en-US"},
    )
    r.raise_for_status()
    results = [i for i in r.json()["results"] if i["media_type"] in ("movie", "tv")]
    if not results:
        return None
    norm = title.strip().casefold()
    exact = [i for i in results if i.get("title", i.get("name", "")).strip().casefold() == norm]
    return exact[0] if exact else results[0]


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
        async with httpx.AsyncClient(headers=_headers(), timeout=15) as client:
            await _get_genres(client, "movie")  # prefetch so tasks don't race
            await _get_genres(client, "tv")

            async def one(t):
                query = (overrides.get(cache.norm(t)) or {}).get("query", t)
                async with sem:
                    return t, await _lookup(client, query)

            fetched = dict(await asyncio.gather(*(one(t) for t in todo)))
        await cache.put_many(fetched)
        result.update(fetched)

    return {t: result[canon[cache.norm(t)]] for t in titles}
