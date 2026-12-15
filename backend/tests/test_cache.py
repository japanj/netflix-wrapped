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


def test_partial_failure_does_not_cache_failed_titles(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "CACHE_PATH", tmp_path / "c2.db")
    monkeypatch.setattr(config, "TURSO_URL", "")
    monkeypatch.setattr(config, "OVERRIDES_PATH", tmp_path / "o2.json")
    calls = []
    fail_flaky = True

    async def fake_lookup(client, q):
        calls.append(q)
        if q == "Flaky" and fail_flaky:
            raise RuntimeError("transient error")
        return {"tmdb_id": 2, "matched_title": q, "media_type": "movie", "genres": ["Action"]}

    async def fake_genres(client, mt):
        return {}

    monkeypatch.setattr(tmdb, "_lookup", fake_lookup)
    monkeypatch.setattr(tmdb, "_get_genres", fake_genres)
    monkeypatch.setattr(tmdb, "_headers", lambda: {})

    r1 = asyncio.run(tmdb.get_title_info(["Good", "Flaky"]))
    assert r1["Good"]["genres"] == ["Action"]
    assert r1["Flaky"] is None
    assert sorted(calls) == ["Flaky", "Good"]

    calls.clear()
    fail_flaky = False
    r2 = asyncio.run(tmdb.get_title_info(["Good", "Flaky"]))
    assert r2["Flaky"]["genres"] == ["Action"]
    assert calls == ["Flaky"]  # Good served from cache; Flaky retried and now cached