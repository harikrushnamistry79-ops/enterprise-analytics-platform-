from __future__ import annotations

import logging
import os
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from slowapi.errors import RateLimitExceeded
from starlette.middleware.base import BaseHTTPMiddleware

from app.api.v1.realtime import ws_router
from app.api.v1.router import api_v1_router
from app.core.config import settings
from app.core.database import async_engine, ping_postgres
from app.core.mongodb import close_mongo, ensure_mongo_indexes, init_mongo, ping_mongo
from app.core.rate_limit import limiter, rate_limit_exceeded_handler
from app.core.redis_client import close_redis, init_redis, ping_redis
from app.core.storage import ping_minio


logger = logging.getLogger(__name__)


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """Attach standard HTTP security headers and prevent caching on auth responses."""

    async def dispatch(self, request: Request, call_next):
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        if request.url.path.startswith(f"{settings.API_V1_PREFIX}/auth"):
            response.headers["Cache-Control"] = "no-store"
        return response


@asynccontextmanager
async def lifespan(_: FastAPI):
    """Manage startup and shutdown lifecycle for backing connections."""
    await init_mongo()
    try:
        await ensure_mongo_indexes()
    except Exception:
        pass
    await init_redis()
    try:
        yield
    finally:
        await close_redis()
        await close_mongo()
        await async_engine.dispose()


app = FastAPI(
    title=settings.APP_NAME,
    version="0.4.0",
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan,
)

app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, rate_limit_exceeded_handler)
app.add_middleware(SecurityHeadersMiddleware)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.BACKEND_CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(Exception)
async def unhandled_exception_handler(_: Request, exc: Exception) -> JSONResponse:
    logger.exception("Unhandled server exception: %s", type(exc).__name__)
    return JSONResponse(
        status_code=500,
        content={
            "success": False,
            "data": None,
            "meta": None,
            "error": {
                "code": "INTERNAL_SERVER_ERROR",
                "message": "An unexpected internal error occurred.",
            },
        },
    )


@app.exception_handler(HTTPException)
async def http_exception_handler(_: Request, exc: HTTPException) -> JSONResponse:
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "success": False,
            "data": None,
            "meta": None,
            "error": {
                "code": f"HTTP_{exc.status_code}",
                "message": str(exc.detail),
            },
        },
    )


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(_: Request, exc: RequestValidationError) -> JSONResponse:
    first_err = exc.errors()[0] if exc.errors() else {}
    loc = ".".join(str(p) for p in first_err.get("loc", ()))
    msg = first_err.get("msg", "Request validation failed.")
    return JSONResponse(
        status_code=422,
        content={
            "success": False,
            "data": None,
            "meta": None,
            "error": {
                "code": "VALIDATION_ERROR",
                "message": f"{loc}: {msg}" if loc else msg,
            },
        },
    )


@app.get(f"{settings.API_V1_PREFIX}/health", tags=["System"])
async def health_check() -> dict[str, Any]:
    """Verify backing infrastructure connectivity."""
    services: dict[str, str] = {}

    for name, check in (
        ("postgres", ping_postgres),
        ("mongodb", ping_mongo),
        ("redis", ping_redis),
    ):
        try:
            ok_flag = await check()
            services[name] = "up" if ok_flag else "down"
        except Exception as exc:
            services[name] = f"error: {type(exc).__name__}"

    try:
        services["minio"] = "up" if ping_minio() else "down"
    except Exception as exc:
        services["minio"] = f"error: {type(exc).__name__}"

    overall = "healthy" if all(v == "up" for v in services.values()) else "degraded"
    return {
        "success": overall == "healthy",
        "data": {
            "status": overall,
            "environment": settings.APP_ENV,
            "services": services,
        },
        "meta": None,
        "error": None,
    }


app.include_router(api_v1_router, prefix=settings.API_V1_PREFIX)
app.include_router(ws_router)

_frontend_dist_raw = os.environ.get("FRONTEND_DIST_DIR", "")
_frontend_dist_dir = (
    Path(_frontend_dist_raw).resolve()
    if _frontend_dist_raw
    else Path(__file__).resolve().parents[2] / "frontend_dist"
)
if (_frontend_dist_dir / "index.html").is_file():
    _assets_dir = _frontend_dist_dir / "assets"
    if _assets_dir.is_dir():
        app.mount("/assets", StaticFiles(directory=str(_assets_dir)), name="frontend-assets")

    def _resolve_spa_response(requested_path: str) -> FileResponse:
        cleaned = requested_path.lstrip("/")
        if (
            cleaned == "api"
            or cleaned.startswith("api/")
            or cleaned == "ws"
            or cleaned.startswith("ws/")
        ):
            raise HTTPException(status_code=404, detail="Not Found")
        if cleaned:
            candidate = (_frontend_dist_dir / cleaned).resolve()
            if candidate.is_relative_to(_frontend_dist_dir) and candidate.is_file():
                return FileResponse(candidate)
        return FileResponse(_frontend_dist_dir / "index.html")

    @app.get("/", include_in_schema=False)
    async def serve_spa_root() -> FileResponse:
        return _resolve_spa_response("")

    @app.get("/{full_path:path}", include_in_schema=False)
    async def serve_spa_fallback(full_path: str) -> FileResponse:
        return _resolve_spa_response(full_path)
