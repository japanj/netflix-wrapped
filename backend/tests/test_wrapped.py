from fastapi.testclient import TestClient

from app import main, tmdb

CSV = b"""Title,Date
Love Hard,16/11/2026
WWE NXT: 2026: November 17,18/11/2026
WWE NXT: 2026: November 24,19/11/2026
Haikyu!!: Season 1: Ep 1,20/11/2026
Unknown Thing,22/11/2026
Old Movie,01/05/2025
"""

async def fake_info(titles):
    db = {
        "Love Hard": {"genres": ["Comedy", "Romance"]},
        "WWE NXT": {"genres": ["Drama", "Reality"]},
        "Haikyu!!": {"genres": ["Animation", "Drama"]},
    }
    return {t: db.get(t) for t in titles}

def test_genres(monkeypatch):
    monkeypatch.setattr(tmdb, "get_title_info", fake_info)
    c = TestClient(main.app)
    r = c.post("/api/genres", json={"titles": ["Love Hard", "Nope"]})
    assert r.status_code == 200
    assert r.json()["Love Hard"]["genres"] == ["Comedy", "Romance"]
    assert r.json()["Nope"] is None
    assert c.post("/api/genres", json={"titles": [""]}).status_code == 422


def test_security_controls(monkeypatch):
    async def boom(titles):
        raise RuntimeError("secret internal detail")

    monkeypatch.setattr(tmdb, "get_title_info", boom)
    c = TestClient(main.app)
    r = c.post("/api/genres", json={"titles": ["Test"]})
    assert r.status_code == 500
    assert "secret" not in r.text

    big = c.post(
        "/api/genres",
        content=b"x" * (main.MAX_BODY + 1),
        headers={"Content-Type": "application/json"},
    )
    assert big.status_code == 413

    class FakeReq:
        def __init__(self, xff, host="10.0.0.1"):
            self.headers = {"x-forwarded-for": xff} if xff else {}
            self.client = type("C", (), {"host": host})()

    assert main._client_ip(FakeReq("9.9.9.9, 1.2.3.4")) == "1.2.3.4"
    assert main._client_ip(FakeReq("")) == "10.0.0.1"


def test_search_prefix_fallback(monkeypatch):
    import asyncio

    queries = []

    async def fake_get_json(client, url, params):
        q = params["query"]
        queries.append(q)
        if q == "Spider-Man: Across the Spider-Verse":
            return {"results": [{"id": 1, "media_type": "movie", "title": "Spider-Man: Across the Spider-Verse"}]}
        if q == "The Alienist":
            return {
                "results": [
                    {"id": 10, "media_type": "movie", "title": "The Alienist Documentary"},
                    {"id": 11, "media_type": "tv", "name": "The Alienist"},
                ]
            }
        if q == "Some Movie":
            return {"results": [{"id": 20, "media_type": "movie", "title": "Some Movie"}]}
        return {"results": []}

    monkeypatch.setattr(tmdb, "_get_json", fake_get_json)

    m = asyncio.run(tmdb._search(None, "Spider-Man: Across the Spider-Verse"))
    assert m["id"] == 1 and queries == ["Spider-Man: Across the Spider-Verse"]

    queries.clear()
    tv = asyncio.run(tmdb._search(None, "The Alienist: The Boy on the Bridge"))
    assert tv["id"] == 11 and tv["media_type"] == "tv"
    assert queries == ["The Alienist: The Boy on the Bridge", "The Alienist"]

    queries.clear()
    mv = asyncio.run(tmdb._search(None, "Some Movie: Alt Subtitle"))
    assert mv["id"] == 20 and mv["media_type"] == "movie"
    assert queries == ["Some Movie: Alt Subtitle", "Some Movie"]

    queries.clear()
    assert asyncio.run(tmdb._search(None, "NoColonMiss")) is None
    assert queries == ["NoColonMiss"]