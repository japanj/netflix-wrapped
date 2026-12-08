import httpx
from fastapi import FastAPI, File, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware

from . import config, processing, stats, tmdb

app = FastAPI(title="Netflix Wrapped API")
app.add_middleware(
    CORSMiddleware, allow_origins=config.CORS_ORIGINS, allow_methods=["*"], allow_headers=["*"]
)


@app.get("/api/health")
def health():
    return {"status": "ok", "tmdb_configured": bool(config.TMDB_API_KEY)}


@app.post("/api/wrapped")
async def wrapped(
    file: UploadFile = File(..., description="NetflixViewingHistory.csv"),
    year: int | None = Query(None, description="Defaults to the latest year in the data"),
):
    try:
        df = processing.load_viewing_history(await file.read())
    except Exception as e:
        raise HTTPException(400, f"Could not read CSV: {e}")
    if df.empty:
        raise HTTPException(400, "No valid rows found")

    year = year or int(df["Year"].max())
    selected, movies, series = processing.split_movies_series(df, year)
    if selected.empty:
        raise HTTPException(404, f"No viewing activity in {year}")

    keys = list(dict.fromkeys([*movies["Title"], *series["Show"]]))
    try:
        title_info = await tmdb.get_title_info(keys)
    except RuntimeError as e:
        raise HTTPException(500, str(e))
    except httpx.HTTPError as e:
        raise HTTPException(502, f"TMDB request failed: {e}")

    return {
        "year": year,
        "available_years": sorted(int(y) for y in df["Year"].unique()),
        "totals": stats.totals(movies, series),
        "monthly": stats.monthly(selected),
        "weekday": stats.weekday(selected),
        "longest_streak": stats.longest_streak(selected),
        "top_series": stats.top_series(series),
        "recent_movies": stats.recent_movies(movies),
        "first_last": stats.first_last(movies, series),
        "genres": stats.genre_stats(movies, series, title_info),
    }
