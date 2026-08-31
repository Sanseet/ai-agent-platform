
from __future__ import annotations

import json

from app import cache, mcp_client


async def call_tool_cached(tool_name: str, arguments: dict) -> tuple[dict, bool]:
    cached_result = await cache.get_cached(tool_name, arguments)
    if cached_result is not None:
        return json.loads(cached_result), True

    result_json = await mcp_client.call_tool(tool_name, arguments)
    await cache.set_cached(tool_name, arguments, result_json)
    return json.loads(result_json), False
