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


def test_wrapped(monkeypatch):
    monkeypatch.setattr(tmdb, "get_title_info", fake_info)
    c = TestClient(main.app)
    r = c.post("/api/wrapped", files={"file": ("h.csv", CSV)})
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["year"] == 2026
    assert d["totals"] == {"views": 5, "days_watched": 5, "movies_watched": 2, "unique_movies": 2, "series_episodes": 3, "unique_series": 2}
    assert d["longest_streak"]["days"] == 3
    assert d["genres"]["top_genre"] == "Drama"
    assert d["genres"]["unmatched_titles"] == ["Unknown Thing"]
    assert d["top_series"][0] == {"title": "WWE NXT", "plays": 2, "last_watched": "2026-11-19"}
    assert [m["title"] for m in d["recent_movies"]] == ["Unknown Thing", "Love Hard"]
    assert d["first_last"]["first"]["title"] == "Love Hard"
    assert d["first_last"]["last"]["title"] == "Unknown Thing"    
    assert d["top_titles"][0]["last_watched"] == "2026-11-19"
    assert d["available_years"] == [2025, 2026]


def test_us_style_dates(monkeypatch):
    monkeypatch.setattr(tmdb, "get_title_info", fake_info)
    csv = b"Title,Date\nLove Hard,11/18/26\nWWE NXT: x,11/16/26\n"
    r = TestClient(main.app).post("/api/wrapped", files={"file": ("h.csv", csv)})
    assert r.status_code == 200 and r.json()["year"] == 2026
