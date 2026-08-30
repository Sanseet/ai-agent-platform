"""Fixed-window rate limiting via a single Redis INCR + EXPIRE.

This is the simplest correct rate limiter, not the most precise one: a
client can burst up to 2x the limit right at a window boundary (e.g. 30
requests in the last second of one minute, then 30 more in the first
second of the next). A sliding-window-log or token-bucket algorithm
avoids that, at the cost of more Redis operations per request. For a
fresher project the fixed window is the right tradeoff -- it's one round
trip to Redis and the boundary-burst behavior is easy to explain and
reason about, versus meaningfully more code for a guarantee this project
doesn't need.
"""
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
    """Returns (allowed, current_count) for the current 60-second window."""
    window = int(time.time() // 60)
    key = f"rate_limit:{client_key}:{window}"

    r = get_redis()
    count = await r.incr(key)
    if count == 1:
        await r.expire(key, 60)

    return count <= settings.RATE_LIMIT_PER_MINUTE, count
