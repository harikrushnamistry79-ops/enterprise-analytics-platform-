from __future__ import annotations

import redis.asyncio as aioredis

from app.core.config import settings


class RedisManager:
    client: aioredis.Redis | None = None


redis_manager = RedisManager()


async def init_redis() -> None:
    if redis_manager.client is None:
        redis_manager.client = aioredis.from_url(
            settings.effective_redis_url,
            encoding="utf-8",
            decode_responses=True,
            socket_connect_timeout=3,
        )


async def close_redis() -> None:
    if redis_manager.client is not None:
        await redis_manager.client.aclose()
        redis_manager.client = None


def get_redis() -> aioredis.Redis:
    if redis_manager.client is None:
        raise RuntimeError("Redis client has not been initialized.")
    return redis_manager.client


async def ping_redis() -> bool:
    if redis_manager.client is None:
        await init_redis()
    assert redis_manager.client is not None
    return bool(await redis_manager.client.ping())
