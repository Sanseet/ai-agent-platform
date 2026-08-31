from __future__ import annotations

import time

import redis.asyncio as redis

from app.config import settings

_redis: redis.Redis | None = None


def get_redis() -> redis.Redis:
    global _redis
    if _redis is None:
        _redis = redis.from_url(settings.REDIS_URL, decode_responses=True)
    return _redis


async def is_allowed(client_key: str) -> tuple[bool, int]:
    window = int(time.time() // 60)
    key = f"rate_limit:{client_key}:{window}"

    r = get_redis()
    count = await r.incr(key)
    if count == 1:
        await r.expire(key, 60)

    return count <= settings.RATE_LIMIT_PER_MINUTE, count
