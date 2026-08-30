"""One place that calls an MCP tool through the Redis cache.

Pulled out of agent.py so both the rule-based chain (agent.py) and the
LLM's multi-turn tool loop (llm_planner.py) go through identical caching
behavior, without agent.py and llm_planner.py importing each other.
"""
from __future__ import annotations

import json

from app import cache, mcp_client


async def call_tool_cached(tool_name: str, arguments: dict) -> tuple[dict, bool]:
    """Returns (result_dict, cache_hit)."""
    cached_result = await cache.get_cached(tool_name, arguments)
    if cached_result is not None:
        return json.loads(cached_result), True

    result_json = await mcp_client.call_tool(tool_name, arguments)
    await cache.set_cached(tool_name, arguments, result_json)
    return json.loads(result_json), False
