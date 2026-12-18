"""FastAPI endpoints for inspecting and testing MCP tool discovery & execution."""

from typing import Any

from fastapi import APIRouter, HTTPException, Request, status
from pydantic import BaseModel, Field

from nexusiq.config import Settings
from nexusiq.core.security import enforce_rate_limit, verify_api_auth
from nexusiq.core.sql_guard import UnsafeSQLError
from nexusiq.mcp_clients.manager import OlistMCPClientManager

router = APIRouter(prefix="/mcp", tags=["mcp"])

ALLOWED_READONLY_TOOLS: set[str] = {
    "get_monthly_revenue_trend",
    "get_delivery_performance_by_state",
    "get_category_revenue_drivers",
    "run_readonly_sql",
    "search_enterprise_knowledge",
}


class ToolCallRequest(BaseModel):
    """JSON body for invoking an MCP tool."""

    arguments: dict[str, Any] = Field(default_factory=dict)


def _get_mcp_manager(request: Request) -> OlistMCPClientManager:
    manager: OlistMCPClientManager | None = getattr(request.app.state, "mcp_manager", None)
    if manager is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="MCP client manager is not initialized.",
        )
    return manager


@router.get("/tools")
async def list_mcp_tools(request: Request) -> dict[str, Any]:
    """List tools dynamically discovered from the olist-intel MCP server."""
    settings: Settings = request.app.state.settings
    verify_api_auth(request, settings)
    manager = _get_mcp_manager(request)
    tools = await manager.list_tools()
    return {"server": "olist-intel", "count": len(tools), "tools": tools}


@router.get("/resources/schema")
async def read_schema_resource(request: Request) -> dict[str, str]:
    """Read the olist://schema/overview MCP resource."""
    settings: Settings = request.app.state.settings
    verify_api_auth(request, settings)
    manager = _get_mcp_manager(request)
    content = await manager.read_resource("olist://schema/overview")
    return {"uri": "olist://schema/overview", "content": content}


@router.post("/tools/{tool_name}")
async def invoke_mcp_tool(
    tool_name: str,
    payload: ToolCallRequest,
    request: Request,
) -> dict[str, Any]:
    """Invoke an allowlisted read-only MCP tool by name."""
    settings: Settings = request.app.state.settings
    verify_api_auth(request, settings)
    enforce_rate_limit(
        request,
        settings,
        bucket="mcp_tools",
        limit=settings.rate_limit_default_per_min,
    )
    if tool_name not in ALLOWED_READONLY_TOOLS:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Unknown or disallowed MCP tool {tool_name!r}.",
        )
    manager = _get_mcp_manager(request)
    try:
        result = await manager.call_tool(tool_name, payload.arguments)
    except (ValueError, UnsafeSQLError, RuntimeError) as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="MCP tool invocation failed.",
        ) from exc
    return {"tool": tool_name, "result": result}
