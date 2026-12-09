import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

TMDB_API_KEY = os.getenv("TMDB_API_KEY", "")
TMDB_BASE_URL = "https://api.themoviedb.org/3"
CACHE_PATH = Path(os.getenv("TMDB_CACHE_PATH", ".cache/tmdb.db"))
CORS_ORIGINS = os.getenv("CORS_ORIGINS", "http://localhost:5173").split(",")
TMDB_CONCURRENCY = int(os.getenv("TMDB_CONCURRENCY", "8"))
OVERRIDES_PATH = Path(os.getenv("TMDB_OVERRIDES_PATH", "overrides.json"))
TURSO_URL = os.getenv("TURSO_URL", "").replace("libsql://", "https://").rstrip("/")
TURSO_TOKEN = os.getenv("TURSO_TOKEN", "")
MAX_NEW_LOOKUPS = int(os.getenv("MAX_NEW_LOOKUPS", "300"))