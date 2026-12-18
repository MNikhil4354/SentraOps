"""End-to-end integration tests for the olist-intel MCP server and client."""

import pytest

from nexusiq.config import get_settings
from nexusiq.mcp_clients.manager import OlistMCPClientManager


@pytest.mark.anyio
async def test_mcp_discovers_tools_and_reads_schema_resource() -> None:
    """MCP client spawns olist-intel over stdio, discovers 4 tools, and reads schema."""
    settings = get_settings()
    manager = OlistMCPClientManager(settings)

    tools = await manager.list_tools()
    tool_names = {t["name"] for t in tools}
    assert {
        "get_monthly_revenue_trend",
        "get_delivery_performance_by_state",
        "get_category_revenue_drivers",
        "run_readonly_sql",
    }.issubset(tool_names)

    schema_text = await manager.read_resource("olist://schema/overview")
    assert "order_items" in schema_text
    assert "GMV" in schema_text


@pytest.mark.anyio
async def test_mcp_executes_revenue_and_category_drivers_against_live_db() -> None:
    """MCP tools query real PostgreSQL Olist data via nexusiq_readonly."""
    settings = get_settings()
    manager = OlistMCPClientManager(settings)

    trend = await manager.call_tool(
        "get_monthly_revenue_trend",
        {"start_month": "2018-07", "end_month": "2018-08"},
    )
    assert len(trend["months"]) == 2
    assert trend["months"][1]["month"] == "2018-08"

    drivers = await manager.call_tool(
        "get_category_revenue_drivers",
        {"baseline_month": "2018-07", "target_month": "2018-08", "limit": 5},
    )
    assert len(drivers["drivers"]) == 5


@pytest.mark.anyio
async def test_mcp_readonly_sql_blocks_drop_table() -> None:
    """MCP SQL tool enforces sqlglot AST read-only guard over protocol."""
    settings = get_settings()
    manager = OlistMCPClientManager(settings)

    with pytest.raises(RuntimeError):
        await manager.call_tool("run_readonly_sql", {"sql": "DROP TABLE orders"})
