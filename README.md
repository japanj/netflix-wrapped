# Netflix Wrapped

This web app allow users to drop their Netflix view history (in CSV file format) and create *Netflix Wrapped* for selected year.

**Disclaimer: This is an unofficial project and not affiliated with Netflix or TMDB.**

# Demo
The demo can be accessed via https://netflix-wrapped.likitpanjamanon-p.workers.dev/.

**Remarks:**
The demo website are deployed on free tiers so please expect the delays or slow down in the response.
Currently, the demo website has the following limitations:
- Rate limit: 10 requests/minute and 100 requests/hour
- CSV file size: up to 10 MB
In addition, the viewing activity or CSV file aren't stored and are computed in the browser. Only titles are sent and kept in the database.

# How to run local
## Backend
1. Set environment variables (`backend/.env.example`)
- TMDB_API_KEY: API Key from TMDB
- TURSO_URL: TURSO Database URL
- TURSO_TOKEN: TURSO token
2. Run Backend

`cd backend && uv sync && uv run uvicorn app.main:app --reload`

## Frontend
1. Set environment variables (`frontend/.env.example`)
- VITE_API_URL: Backend URL
2. Run Frontend

`cd frontend && npm i && cp .env.example .env && npm run dev`

To preview Netflix wrapped card:
`npm run cards:preview` renders the cards to `frontend/previews/*.png` from `scripts/sample.json`.

# Limitations
Netflix viewing history contains only *Title* and *Date* column, so it does not say whether title is movie or series. The app infers this from the title pattern (for example, "Show: Season 1: Episode") and from TMDB's media type, which does not come from Netflix. As a result, some titles may occasionally be classified as series instead of movie, or vice versa, and genre matches may be wrong for titles that share a name with another movie or show.

# Attribution
[TMDB API](https://developer.themoviedb.org/docs/getting-started) is used to get basic information of each title including genre and media type (movies or series).