from contextlib import asynccontextmanager
import logging
from typing import Annotated

import httpx
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from slowapi.util import get_remote_address

from . import cache, config, tmdb

logger = logging.getLogger(__name__)

def _client_ip(request: Request) -> str:
    """Resolve client IP from trusted proxy hops in X-Forwarded-For without trusting spoofed left-hand entries."""
    if config.TRUSTED_PROXY_HOPS > 0:
        xff = request.headers.get("x-forwarded-for", "")
        parts = [p.strip() for p in xff.split(",") if p.strip()]
        if len(parts) >= config.TRUSTED_PROXY_HOPS:
            return parts[-config.TRUSTED_PROXY_HOPS]
    return get_remote_address(request)

@asynccontextmanager
async def lifespan(app: FastAPI):
    yield
    await tmdb.close_client()
    await cache.close_client()

limiter = Limiter(key_func=_client_ip)
app = FastAPI(
    title="Netflix Wrapped API",
    docs_url=None,
    redoc_url=None,
    openapi_url=None,
    lifespan=lifespan,
)

app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
app.add_middleware(
    CORSMiddleware,
    allow_origins=config.CORS_ORIGINS,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Content-Type"],
)

MAX_BODY = 300_000  # 1000 titles x 200 chars fits

@app.middleware("http")
async def limit_body(request: Request, call_next):
    if request.method == "POST":
        try:
            size = int(request.headers.get("content-length", ""))
        except ValueError:
            return JSONResponse({"detail": "Content-Length required"}, status_code=411)
        if size > MAX_BODY:
            return JSONResponse({"detail": "Request too large"}, status_code=413)
        body = await request.body()
        if len(body) > MAX_BODY:
            return JSONResponse({"detail": "Request too large"}, status_code=413)
    return await call_next(request)

@app.get("/api/health")
def health():
    return {"status": "ok", "tmdb_configured": bool(config.TMDB_API_KEY)}

Title = Annotated[str, Field(min_length=1, max_length=200)]

class GenreRequest(BaseModel):
    titles: list[Title] = Field(max_length=1000)

@app.post("/api/genres")
@limiter.limit("10/minute;100/hour")
async def genres(request: Request, req: GenreRequest):
    titles = list(dict.fromkeys(req.titles))
    try:
        return await tmdb.get_title_info(titles)
    except RuntimeError:
        logger.exception("Backend configuration or cache error during genre lookup")
        raise HTTPException(500, "Server configuration error")
    except httpx.HTTPError:
        logger.exception("Upstream TMDB/Turso HTTP error during genre lookup")
        raise HTTPException(502, "Upstream genre lookup failed")