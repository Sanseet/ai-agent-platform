
from __future__ import annotations

import hashlib
import json

import redis.asyncio as redis

from app.config import settings

_redis: redis.Redis | None = None

CACHEABLE_TOOLS = {"search_knowledge_base", "system_metrics"}


def get_redis() -> redis.Redis:
    global _redis
    if _redis is None:
        _redis = redis.from_url(settings.REDIS_URL, decode_responses=True)
    return _redis


def _cache_key(tool_name: str, arguments: dict) -> str:
    payload = json.dumps(arguments, sort_keys=True)
    digest = hashlib.sha256(payload.encode()).hexdigest()[:16]
    return f"tool_cache:{tool_name}:{digest}"


async def get_cached(tool_name: str, arguments: dict) -> str | None:
    if tool_name not in CACHEABLE_TOOLS:
        return None
    return await get_redis().get(_cache_key(tool_name, arguments))


async def set_cached(tool_name: str, arguments: dict, value: str) -> None:
    if tool_name not in CACHEABLE_TOOLS:
        return
    await get_redis().set(_cache_key(tool_name, arguments), value, ex=settings.CACHE_TTL_SECONDS)
