"""Thin wrapper around the `mcp` SDK's client for talking to the
MCP Tool Server.

A new streamable-http connection + session is opened per call rather
than kept alive across requests. That's the simple, obviously-correct
choice for a fresher project (no shared-session lifecycle bugs across
concurrent FastAPI requests to reason about); the cost is a bit of
connection setup latency per tool call. A production version would keep
a small pool of long-lived sessions -- worth naming as the next
optimization in an interview, not worth building here.
"""
from __future__ import annotations

from typing import Any

from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client

from app.config import settings


async def list_tools() -> list[dict]:
    async with streamablehttp_client(settings.MCP_SERVER_URL) as (read, write, _):
        async with ClientSession(read, write) as session:
            await session.initialize()
            result = await session.list_tools()
            return [
                {
                    "name": t.name,
                    "description": t.description or "",
                    "input_schema": t.inputSchema,
                }
                for t in result.tools
            ]


async def call_tool(name: str, arguments: dict[str, Any]) -> str:
    """Call an MCP tool and return its result as a JSON text string
    (that's the shape FastMCP returns for dict-returning tools)."""
    async with streamablehttp_client(settings.MCP_SERVER_URL) as (read, write, _):
        async with ClientSession(read, write) as session:
            await session.initialize()
            result = await session.call_tool(name, arguments)
            if result.isError:
                raise RuntimeError(f"MCP tool '{name}' returned an error: {result.content}")
            # FastMCP tools that return a dict come back as a single text block of JSON.
            return result.content[0].text if result.content else "{}"
