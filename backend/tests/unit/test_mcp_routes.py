"""Unit tests for MCP API routes and tool result parsing."""

from unittest.mock import AsyncMock, patch

import pytest
from fastapi.testclient import TestClient
from mcp import types

from nexusiq.main import create_app
from nexusiq.mcp_clients.manager import _parse_tool_result


def test_parse_tool_result_reads_structured_content() -> None:
    """Structured MCP output is returned directly."""
    res = types.CallToolResult(
        content=[types.TextContent(type="text", text="{}")],
        structured_content={"row_count": 2},
        is_error=False,
    )
    assert _parse_tool_result(res) == {"row_count": 2}


def test_parse_tool_result_raises_on_mcp_error() -> None:
    """MCP is_error=True raises RuntimeError with tool message."""
    res = types.CallToolResult(
        content=[types.TextContent(type="text", text="Unsafe SQL rejected")],
        is_error=True,
    )
    with pytest.raises(RuntimeError, match="Unsafe SQL rejected"):
        _parse_tool_result(res)


def test_mcp_routes_list_and_call_tools() -> None:
    """FastAPI MCP endpoints delegate to OlistMCPClientManager cleanly."""
    with (
        patch("nexusiq.main.create_db_pool", new=AsyncMock(side_effect=RuntimeError("no db"))),
        patch(
            "nexusiq.mcp_clients.manager.OlistMCPClientManager.list_tools",
            new=AsyncMock(return_value=[{"name": "get_monthly_revenue_trend", "description": "x"}]),
        ),
        patch(
            "nexusiq.mcp_clients.manager.OlistMCPClientManager.call_tool",
            new=AsyncMock(return_value={"months": [{"month": "2018-08"}]}),
        ),
    ):
        app = create_app()
        with TestClient(app) as client:
            list_resp = client.get("/mcp/tools")
            call_resp = client.post(
                "/mcp/tools/get_monthly_revenue_trend",
                json={"arguments": {"start_month": "2018-07", "end_month": "2018-08"}},
            )

    assert list_resp.status_code == 200
    assert list_resp.json()["count"] == 1
    assert call_resp.status_code == 200
    assert call_resp.json()["result"]["months"][0]["month"] == "2018-08"


def test_metrics_overview_returns_chart_series() -> None:
    """Dashboard metrics overview delegates to read-only MCP trend & delivery tools."""
    with (
        patch("nexusiq.main.create_db_pool", new=AsyncMock(side_effect=RuntimeError("no db"))),
        patch(
            "nexusiq.mcp_clients.manager.OlistMCPClientManager.call_tool",
            new=AsyncMock(
                side_effect=[
                    {"months": [{"month": "2018-08", "gmv_brl": 996973.51}]},
                    {"states": [{"customer_state": "MA", "late_pct": 19.56}]},
                ]
            ),
        ),
    ):
        app = create_app()
        with TestClient(app) as client:
            resp = client.get("/metrics/overview")

    assert resp.status_code == 200
    body = resp.json()
    assert len(body["monthly_trend"]) == 1
    assert body["delivery_by_state"][0]["customer_state"] == "MA"
