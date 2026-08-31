
from mcp.server.fastmcp import FastMCP

from app.config import settings
from app.tools.database_tool import get_customer_orders, get_order_status, get_sales_summary
from app.tools.search_tool import search
from app.tools.metrics_tool import get_system_metrics

mcp = FastMCP("agent-platform-tools", host=settings.MCP_HOST, port=settings.MCP_PORT)


@mcp.tool()
def db_get_customer_orders(customer_name: str) -> dict:
    """Look up recent orders placed by a customer, matched by name."""
    return get_customer_orders(customer_name)


@mcp.tool()
def db_get_order_status(order_id: int) -> dict:
    """Look up the status of a single order by its numeric id."""
    return get_order_status(order_id)


@mcp.tool()
def db_get_sales_summary() -> dict:
    """Return order counts and total revenue grouped by order status."""
    return get_sales_summary()


@mcp.tool()
def search_knowledge_base(query: str) -> dict:
    """Search internal policy/help docs (shipping, refunds, cancellations, accounts)."""
    return search(query)


@mcp.tool()
def system_metrics() -> dict:
    """Return live CPU, memory, and disk usage for the host running the platform."""
    return get_system_metrics()


if __name__ == "__main__":
    mcp.run(transport="streamable-http")
