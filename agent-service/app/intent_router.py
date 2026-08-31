
from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass
class RoutedTool:
    tool_name: str
    arguments: dict


_ORDER_ID_RE = re.compile(r"\border\s*(?:id|#|number)?\s*[:#]?\s*(\d+)\b", re.IGNORECASE)
_CUSTOMER_NAME_RE = re.compile(
    r"(?:orders?\s+(?:for|by|from)|customer)\s+([a-zA-Z][a-zA-Z\s]{1,40})", re.IGNORECASE
)
_ELIGIBILITY_KEYWORDS = ("refund", "cancel", "eligib", "return")


def extract_order_id(user_query: str) -> int | None:
    match = _ORDER_ID_RE.search(user_query)
    return int(match.group(1)) if match else None


def is_eligibility_question(user_query: str) -> bool:
    q_lower = user_query.lower()
    return any(kw in q_lower for kw in _ELIGIBILITY_KEYWORDS)


def route(user_query: str) -> RoutedTool:
    q = user_query.strip()
    q_lower = q.lower()

    order_id_match = _ORDER_ID_RE.search(q)
    if order_id_match:
        return RoutedTool("db_get_order_status", {"order_id": int(order_id_match.group(1))})

    if any(kw in q_lower for kw in ("cpu", "memory", "disk", "system health", "server load", "metrics")):
        return RoutedTool("system_metrics", {})

    if any(kw in q_lower for kw in ("sales", "revenue", "summary", "how many orders")):
        return RoutedTool("db_get_sales_summary", {})

    customer_match = _CUSTOMER_NAME_RE.search(q)
    if customer_match:
        name = customer_match.group(1).strip().rstrip("?.!")
        return RoutedTool("db_get_customer_orders", {"customer_name": name})

    if any(kw in q_lower for kw in ("refund", "cancel", "shipping", "policy", "return", "how do i", "account")):
        return RoutedTool("search_knowledge_base", {"query": q})

    return RoutedTool("search_knowledge_base", {"query": q})
