# Netflix Wrapped backend

    uv sync
    cp .env.example .env        # add TMDB_API_KEY (v4 read access token)
    uv run uvicorn app.main:app --reload
    uv run pytest

POST /api/wrapped  (multipart `file` = NetflixViewingHistory.csv, optional `?year=2026`)

Response now includes `totals.views`, `totals.days_watched` and `top_titles` (title, plays, kind, last_watched).
