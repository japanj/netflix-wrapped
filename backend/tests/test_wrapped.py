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