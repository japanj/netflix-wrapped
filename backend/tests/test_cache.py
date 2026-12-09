import asyncio

from app import cache, config, tmdb


def test_cache_and_overrides(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "CACHE_PATH", tmp_path / "c.db")
    monkeypatch.setattr(config, "TURSO_URL", "")
    monkeypatch.setattr(config, "OVERRIDES_PATH", tmp_path / "o.json")
    (tmp_path / "o.json").write_text('{"Fixed Show": {"genres": ["Drama"], "media_type": "tv"}}')
    calls = []

    async def fake_lookup(client, q):
        calls.append(q)
        return None if q == "Nope" else {"tmdb_id": 1, "matched_title": q, "media_type": "tv", "genres": ["Comedy"]}

    async def fake_genres(client, mt):
        return {}

    monkeypatch.setattr(tmdb, "_lookup", fake_lookup)
    monkeypatch.setattr(tmdb, "_get_genres", fake_genres)
    monkeypatch.setattr(tmdb, "_headers", lambda: {})

    r = asyncio.run(tmdb.get_title_info(["Raw", "raw ", "Nope", "Fixed Show"]))
    assert r["Fixed Show"]["genres"] == ["Drama"] and r["Nope"] is None
    assert sorted(calls) == ["Nope", "Raw"]  # "raw " deduped by normalised key, override skipped API
    calls.clear()
    asyncio.run(tmdb.get_title_info(["RAW", "Nope"]))
    assert calls == []  # hits and fresh misses served from SQLite
