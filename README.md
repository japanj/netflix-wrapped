# Netflix Wrapped

This web app allow users to drop their Netflix view history (in CSV file format) and create *Netflix Wrapped* for selected year.

# Demo
...
## Limitations
Test

# How to run local
- `backend/`  FastAPI + pandas + TMDB (uv). `cd backend && uv sync && uv run uvicorn app.main:app --reload`
- `frontend/` SvelteKit (static). `cd frontend && npm i && cp .env.example .env && npm run dev`

Set `TMDB_API_KEY` in `backend/.env`. In production set `CORS_ORIGINS` (backend) to the frontend URL
and `VITE_API_URL` (frontend, at build time) to the backend URL.

`npm run cards:preview` renders the cards to `frontend/previews/*.png` from `scripts/sample.json`.
