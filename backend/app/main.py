import httpx
from fastapi import FastAPI, File, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware

from . import config, tmdb
from typing import Annotated
from pydantic import BaseModel, Field

from fastapi import FastAPI, File, HTTPException, Query, Request, UploadFile
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from slowapi.util import get_remote_address

limiter = Limiter(key_func=get_remote_address)
app = FastAPI(title="Netflix Wrapped API", docs_url=None, redoc_url=None, openapi_url=None)
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
app.add_middleware(
    CORSMiddleware, allow_origins=config.CORS_ORIGINS, allow_methods=["*"], allow_headers=["*"]
)

@app.get("/api/health")
def health():
    return {"status": "ok", "tmdb_configured": bool(config.TMDB_API_KEY)}

Title = Annotated[str, Field(min_length=1, max_length=200)]

class GenreRequest(BaseModel):
    titles: list[Title] = Field(max_length=1000)

@app.post("/api/genres")
@limiter.limit("20/minute;200/hour")
async def genres(request: Request, req: GenreRequest):
    titles = list(dict.fromkeys(req.titles))
    try:
        return await tmdb.get_title_info(titles)
    except RuntimeError as e:
        raise HTTPException(500, str(e))
    except httpx.HTTPError as e:
        raise HTTPException(502, f"TMDB request failed: {e}")