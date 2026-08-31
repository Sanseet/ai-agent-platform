from __future__ import annotations

import json
import time

from app import intent_router, mcp_client
from app.config import settings, llm_configured
from app.models import AgentResponse, ToolStep
from app.tool_executor import call_tool_cached


def _template_summary(tool_name: str, result: dict) -> str:
   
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
