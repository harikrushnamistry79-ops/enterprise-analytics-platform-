from __future__ import annotations

from fastapi import Request
from fastapi.responses import JSONResponse
from slowapi import Limiter
from slowapi.errors import RateLimitExceeded
from slowapi.util import get_remote_address

from app.core.config import settings

_storage_uri = (
    "memory://"
    if settings.APP_ENV in ("test", "development")
    else settings.effective_redis_url
)

limiter = Limiter(
    key_func=get_remote_address,
    storage_uri=_storage_uri,
    default_limits=["120/minute"],
)


async def rate_limit_exceeded_handler(_: Request, exc: RateLimitExceeded) -> JSONResponse:
    """Return standardized JSON envelope on HTTP 429 rate-limit hits."""
    return JSONResponse(
        status_code=429,
        content={
            "success": False,
            "data": None,
            "meta": None,
            "error": {
                "code": "RATE_LIMIT_EXCEEDED",
                "message": f"Too many requests. Limit: {exc.detail}",
            },
        },
    )
