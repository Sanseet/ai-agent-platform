"""Orchestrates an agent turn.

Two tool-selection strategies, both able to chain more than one tool call
per query now:

- rule_based (default): a deterministic router for single-tool queries,
  plus one hand-written two-step chain for "is this order eligible for a
  refund/cancellation" questions -- the one query type in this project's
  domain that genuinely can't be answered from a single tool. It needs
  the order's *current status* (from MySQL) AND the *policy text* (from
  the knowledge base) to produce a real answer, and which policy question
  to ask depends on the status the first call returned. That
  result-depends-on-previous-result property is what makes this a chain
  and not just two independent lookups.
- llm: hands the MCP tool schemas to Claude and lets it run its own
  multi-turn tool loop (call a tool, see the result, decide whether
  another call is needed, repeat) up to MAX_AGENT_STEPS.

Both paths return the same shape: an ordered list of ToolSteps plus a
final natural-language answer, so `handle_query` doesn't need to know
which strategy produced them.
"""
from __future__ import annotations

import json
import time

from app import intent_router, mcp_client
from app.config import settings, llm_configured
from app.models import AgentResponse, ToolStep
from app.tool_executor import call_tool_cached


def _template_summary(tool_name: str, result: dict) -> str:
    """Deterministic, no-LLM-needed phrasing of a single tool result.
    Used for single-step rule_based queries."""
    if tool_name == "db_get_order_status":
        if not result.get("found"):
            return result.get("message", "Order not found.")
        order = result["order"]
        return (
            f"Order #{order['id']} for {order['customer_name']} "
            f"({order['product_name']}, ₹{order['amount']}) is currently '{order['status']}'."
        )
    if tool_name == "db_get_customer_orders":
        if not result.get("found"):
            return result.get("message", "No matching customer.")
        orders = result["orders"]
        return f"Found {len(orders)} order(s): " + "; ".join(
            f"#{o['id']} {o['product_name']} ({o['status']})" for o in orders
        )
    if tool_name == "db_get_sales_summary":
        parts = [f"{row['status']}: {row['order_count']} orders, ₹{row['total_amount']}" for row in result["summary"]]
        return "Sales summary — " + ", ".join(parts)
    if tool_name == "search_knowledge_base":
        results = result.get("results", [])
        if not results:
            return "No matching policy documents found."
        top = results[0]
        return f"{top['title']}: {top['text']}"
    if tool_name == "system_metrics":
        return (
            f"CPU {result['cpu_percent']}%, "
            f"memory {result['memory']['percent']}% "
            f"({result['memory']['used_mb']}/{result['memory']['total_mb']} MB), "
            f"disk {result['disk']['percent']}%."
        )
    return json.dumps(result)


async def _run_eligibility_chain(order_id: int) -> tuple[list[ToolStep], list[bool], str]:
    """Two-step chain: look up the order, then pick and ask a policy
    question based on what the order's status turned out to be."""
    steps: list[ToolStep] = []
    cache_hits: list[bool] = []

    status_result, hit = await call_tool_cached("db_get_order_status", {"order_id": order_id})
    steps.append(ToolStep(tool_name="db_get_order_status", arguments={"order_id": order_id}, result=status_result))
    cache_hits.append(hit)

    if not status_result.get("found"):
        return steps, cache_hits, status_result.get("message", f"No order with id {order_id}.")

    status = status_result["order"]["status"]
    # The policy question to ask depends on the previous tool's result --
    # this is the "decide the next step based on what came back" part.
    if status == "pending":
        policy_query = "order cancellation policy"
    elif status == "cancelled":
        policy_query = "refund process timeline"
    else:  # shipped / delivered
        policy_query = "cancellation and return policy"

    policy_result, hit = await call_tool_cached("search_knowledge_base", {"query": policy_query})
    steps.append(ToolStep(tool_name="search_knowledge_base", arguments={"query": policy_query}, result=policy_result))
    cache_hits.append(hit)

    top_doc = policy_result["results"][0] if policy_result.get("results") else None

    if status == "pending":
        verdict = f"Yes — order #{order_id} is still 'pending', so it can still be cancelled."
    elif status in ("shipped", "delivered"):
        verdict = (
            f"No — order #{order_id} is already '{status}', so it can't be cancelled now; "
            "it would need to be returned after delivery instead."
        )
    elif status == "cancelled":
        verdict = f"Order #{order_id} is already cancelled."
    else:
        verdict = f"Order #{order_id} is currently '{status}'."

    if top_doc:
        verdict += f" Per policy ({top_doc['title']}): {top_doc['text']}"

    return steps, cache_hits, verdict


async def _run_rule_based(user_query: str) -> tuple[list[ToolStep], list[bool], str]:
    order_id = intent_router.extract_order_id(user_query)

    if order_id is not None and intent_router.is_eligibility_question(user_query):
        return await _run_eligibility_chain(order_id)

    routed = intent_router.route(user_query)
    result, hit = await call_tool_cached(routed.tool_name, routed.arguments)
    step = ToolStep(tool_name=routed.tool_name, arguments=routed.arguments, result=result)
    return [step], [hit], _template_summary(routed.tool_name, result)


async def handle_query(user_query: str) -> AgentResponse:
    start = time.perf_counter()

    if llm_configured():
        from app import llm_planner  # imported lazily so rule_based mode never needs the anthropic SDK configured

        tools = await mcp_client.list_tools()
        steps, cache_hits, answer = await llm_planner.run_agent_loop(
            user_query, tools, max_steps=settings.MAX_AGENT_STEPS
        )
    else:
        steps, cache_hits, answer = await _run_rule_based(user_query)

    latency_ms = int((time.perf_counter() - start) * 1000)

    final_step = steps[-1] if steps else ToolStep(tool_name="none", arguments={}, result={})

    return AgentResponse(
        answer=answer,
        tool_used=final_step.tool_name,
        tool_arguments=final_step.arguments,
        tool_result=final_step.result,
        steps=steps,
        cache_hit=any(cache_hits),
        latency_ms=latency_ms,
    )
