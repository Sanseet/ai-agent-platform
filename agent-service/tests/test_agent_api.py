"""These tests exercise the FastAPI app through TestClient, but replace
the three external dependencies (MCP tool server, MySQL, Redis) with
fakes/monkeypatches. That keeps them fast and dependency-free while still
testing the real request -> routing -> response pipeline, which is the
part of this service most worth testing; a live-MySQL/live-Redis
integration test is a reasonable next step but needs the docker-compose
stack running, so it's kept out of the default test run.
"""
import json

import pytest
from fastapi.testclient import TestClient

from app import agent, cache, db, main, mcp_client


@pytest.fixture(autouse=True)
def no_op_audit_log(monkeypatch):
    monkeypatch.setattr(db, "log_agent_query", lambda **kwargs: None)


@pytest.fixture(autouse=True)
def no_cache(monkeypatch):
    # Skip Redis entirely for these tests -- cache.py's own behavior
    # (hashing, TTL) is exercised separately; here we just want it inert.
    async def _get_cached(tool_name, arguments):
        return None

    async def _set_cached(tool_name, arguments, value):
        return None

    monkeypatch.setattr(cache, "get_cached", _get_cached)
    monkeypatch.setattr(cache, "set_cached", _set_cached)


@pytest.fixture
def client():
    return TestClient(main.app)


def test_health(client):
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json()["status"] == "ok"


def test_query_order_status_end_to_end(monkeypatch, client):
    async def fake_call_tool(name, arguments):
        assert name == "db_get_order_status"
        assert arguments == {"order_id": 42}
        return json.dumps(
            {
                "found": True,
                "order": {
                    "id": 42,
                    "status": "shipped",
                    "product_name": "Keyboard",
                    "amount": "3499.00",
                    "customer_name": "Asha Rao",
                },
            }
        )

    monkeypatch.setattr(mcp_client, "call_tool", fake_call_tool)

    resp = client.post("/query", json={"query": "what's the status of order 42?"})

    assert resp.status_code == 200
    data = resp.json()
    assert data["tool_used"] == "db_get_order_status"
    assert "shipped" in data["answer"]
    assert data["cache_hit"] is False


def test_query_rejects_empty_string(client):
    resp = client.post("/query", json={"query": "   "})
    assert resp.status_code == 400


def test_query_search_fallback(monkeypatch, client):
    async def fake_call_tool(name, arguments):
        assert name == "search_knowledge_base"
        return json.dumps(
            {
                "query": arguments["query"],
                "results": [{"id": "kb-3", "title": "Refund process", "text": "Refunds take 5-7 days."}],
                "result_count": 1,
            }
        )

    monkeypatch.setattr(mcp_client, "call_tool", fake_call_tool)

    resp = client.post("/query", json={"query": "how does the refund process work?"})

    assert resp.status_code == 200
    data = resp.json()
    assert data["tool_used"] == "search_knowledge_base"
    assert "Refund process" in data["answer"]


def test_query_eligibility_chain_calls_two_tools_in_order(monkeypatch, client):
    """The interesting new behavior: a single query triggers two tool
    calls, where the second call's arguments depend on the first call's
    result (policy_query differs by order status)."""
    calls = []

    async def fake_call_tool(name, arguments):
        calls.append((name, arguments))
        if name == "db_get_order_status":
            assert arguments == {"order_id": 4}
            return json.dumps(
                {
                    "found": True,
                    "order": {
                        "id": 4,
                        "status": "delivered",
                        "product_name": "27-inch Monitor",
                        "amount": "15999.00",
                        "customer_name": "Priya Nair",
                    },
                }
            )
        if name == "search_knowledge_base":
            # Because status was "delivered" (not "pending"), agent.py
            # should ask about cancellation/return policy, not the
            # cancellation-only or refund-timeline variants.
            assert arguments == {"query": "cancellation and return policy"}
            return json.dumps(
                {
                    "query": arguments["query"],
                    "results": [
                        {
                            "id": "kb-1",
                            "title": "Order cancellation policy",
                            "text": "Once an order is 'shipped', it cannot be cancelled.",
                        }
                    ],
                    "result_count": 1,
                }
            )
        raise AssertionError(f"unexpected tool call: {name}")

    monkeypatch.setattr(mcp_client, "call_tool", fake_call_tool)

    resp = client.post("/query", json={"query": "is order 4 eligible for a refund?"})

    assert resp.status_code == 200
    data = resp.json()

    assert [name for name, _ in calls] == ["db_get_order_status", "search_knowledge_base"]
    assert len(data["steps"]) == 2
    assert data["steps"][0]["tool_name"] == "db_get_order_status"
    assert data["steps"][1]["tool_name"] == "search_knowledge_base"
    # Final answer should reflect that "delivered" means NOT cancellable now.
    assert "No" in data["answer"] or "cancel" in data["answer"].lower()
    assert data["tool_used"] == "search_knowledge_base"  # final step, for backward compat


def test_query_single_step_still_produces_one_step_entry(monkeypatch, client):
    async def fake_call_tool(name, arguments):
        return json.dumps(
            {
                "found": True,
                "order": {
                    "id": 42,
                    "status": "shipped",
                    "product_name": "Keyboard",
                    "amount": "3499.00",
                    "customer_name": "Asha Rao",
                },
            }
        )

    monkeypatch.setattr(mcp_client, "call_tool", fake_call_tool)

    resp = client.post("/query", json={"query": "what's the status of order 42?"})

    data = resp.json()
    assert len(data["steps"]) == 1
    assert data["steps"][0]["tool_name"] == "db_get_order_status"
