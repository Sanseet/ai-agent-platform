"""Database Tool: the only way the agent is allowed to touch MySQL.

Design decision worth defending in an interview: this tool does NOT accept
arbitrary SQL from the LLM. An LLM that can write its own SQL is an LLM
that can be prompt-injected into running `DROP TABLE orders`. Instead we
expose a small, fixed set of *operations* (get_customer_orders,
get_order_status, get_sales_summary) each with its own parameterized
query. The LLM picks an operation and fills in typed arguments -- it
never sees or writes raw SQL.
"""
from __future__ import annotations

from app.db import run_query


def get_customer_orders(customer_name: str) -> dict:
    """Look up recent orders for a customer by (partial, case-insensitive) name."""
    rows = run_query(
        """
        SELECT o.id, o.product_name, o.amount, o.status, o.created_at
        FROM orders o
        JOIN customers c ON c.id = o.customer_id
        WHERE c.name LIKE :name
        ORDER BY o.created_at DESC
        LIMIT 20
        """,
        {"name": f"%{customer_name}%"},
    )
    if not rows:
        return {"found": False, "message": f"No customer matching '{customer_name}'."}
    return {"found": True, "orders": rows}


def get_order_status(order_id: int) -> dict:
    rows = run_query(
        """
        SELECT o.id, o.status, o.product_name, o.amount, c.name AS customer_name
        FROM orders o
        JOIN customers c ON c.id = o.customer_id
        WHERE o.id = :order_id
        """,
        {"order_id": order_id},
    )
    if not rows:
        return {"found": False, "message": f"No order with id {order_id}."}
    return {"found": True, "order": rows[0]}


def get_sales_summary() -> dict:
    """Aggregate order counts/revenue by status. Used by both the direct
    query path and the async 'report' job the worker runs."""
    rows = run_query(
        """
        SELECT status, COUNT(*) AS order_count, COALESCE(SUM(amount), 0) AS total_amount
        FROM orders
        GROUP BY status
        """
    )
    return {"summary": rows}


# name -> callable, used by both the MCP server registration and tests
OPERATIONS = {
    "get_customer_orders": get_customer_orders,
    "get_order_status": get_order_status,
    "get_sales_summary": get_sales_summary,
}
