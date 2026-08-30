"""Tests the Groq loop's tool-call plumbing (format conversion, the
multi-turn message sequence, extracting a final answer) against a fake
Groq client -- no real API key or network call needed. This is the part
most worth testing here: the OpenAI-compatible wire format (tool_calls
on the assistant message, role="tool" replies keyed by tool_call_id) is
easy to get subtly wrong, and a mistake there fails silently as "the
model just didn't call a tool" rather than a clear error.
"""
import json
from types import SimpleNamespace

import pytest

from app import llm_planner
from app.config import settings


def _tool_call(call_id, name, arguments):
    return SimpleNamespace(
        id=call_id,
        function=SimpleNamespace(name=name, arguments=json.dumps(arguments)),
        model_dump=lambda: {
            "id": call_id,
            "type": "function",
            "function": {"name": name, "arguments": json.dumps(arguments)},
        },
    )


def _completion(content=None, tool_calls=None):
    message = SimpleNamespace(content=content, tool_calls=tool_calls)
    return SimpleNamespace(choices=[SimpleNamespace(message=message)])


MCP_TOOLS = [
    {"name": "db_get_order_status", "description": "look up an order", "input_schema": {"type": "object"}},
    {"name": "search_knowledge_base", "description": "search policy docs", "input_schema": {"type": "object"}},
]


@pytest.fixture(autouse=True)
def groq_provider(monkeypatch):
    monkeypatch.setattr(settings, "LLM_PROVIDER", "groq")
    monkeypatch.setattr(settings, "GROQ_API_KEY", "test-key")
    monkeypatch.setattr(llm_planner, "_groq_client", None)


@pytest.mark.asyncio
async def test_groq_loop_answers_directly_with_no_tool_call(monkeypatch):
    class FakeClient:
        class chat:
            class completions:
                @staticmethod
                def create(**kwargs):
                    assert kwargs["tools"][0]["type"] == "function"
                    assert kwargs["tools"][0]["function"]["name"] == "db_get_order_status"
                    return _completion(content="I don't need a tool for that.")

    monkeypatch.setattr(llm_planner, "_get_groq_client", lambda: FakeClient())

    steps, cache_hits, answer = await llm_planner.run_agent_loop("hello", MCP_TOOLS, max_steps=3)

    assert steps == []
    assert answer == "I don't need a tool for that."


@pytest.mark.asyncio
async def test_groq_loop_calls_tool_then_answers(monkeypatch):
    calls = {"n": 0}

    async def fake_call_tool_cached(name, arguments):
        assert name == "db_get_order_status"
        assert arguments == {"order_id": 4}
        return {"found": True, "order": {"id": 4, "status": "delivered"}}, False

    monkeypatch.setattr(llm_planner, "call_tool_cached", fake_call_tool_cached)

    class FakeClient:
        class chat:
            class completions:
                @staticmethod
                def create(**kwargs):
                    calls["n"] += 1
                    if calls["n"] == 1:
                        tc = _tool_call("call_1", "db_get_order_status", {"order_id": 4})
                        return _completion(content=None, tool_calls=[tc])
                    # Second turn: assistant should have gotten the tool
                    # result back as a role="tool" message.
                    tool_messages = [m for m in kwargs["messages"] if m["role"] == "tool"]
                    assert len(tool_messages) == 1
                    assert tool_messages[0]["tool_call_id"] == "call_1"
                    assert "delivered" in tool_messages[0]["content"]
                    return _completion(content="Order 4 has been delivered.")

    monkeypatch.setattr(llm_planner, "_get_groq_client", lambda: FakeClient())

    steps, cache_hits, answer = await llm_planner.run_agent_loop(
        "what's the status of order 4?", MCP_TOOLS, max_steps=3
    )

    assert len(steps) == 1
    assert steps[0].tool_name == "db_get_order_status"
    assert answer == "Order 4 has been delivered."


@pytest.mark.asyncio
async def test_groq_loop_respects_max_steps(monkeypatch):
    async def fake_call_tool_cached(name, arguments):
        return {"ok": True}, False

    monkeypatch.setattr(llm_planner, "call_tool_cached", fake_call_tool_cached)

    class FakeClient:
        class chat:
            class completions:
                @staticmethod
                def create(**kwargs):
                    # Always "wants" another tool call -- the loop must
                    # still stop at max_steps rather than looping forever.
                    tc = _tool_call("call_x", "search_knowledge_base", {"query": "x"})
                    return _completion(content=None, tool_calls=[tc])

    monkeypatch.setattr(llm_planner, "_get_groq_client", lambda: FakeClient())

    steps, cache_hits, answer = await llm_planner.run_agent_loop("loop forever?", MCP_TOOLS, max_steps=2)

    assert len(steps) == 2
    assert "2-tool-call limit" in answer
