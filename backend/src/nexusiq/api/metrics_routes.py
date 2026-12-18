"""Dashboard overview metrics endpoint backed by read-only Olist MCP/SQL queries."""

import asyncio
import time
from typing import Any

from fastapi import APIRouter, HTTPException, Request, status

from nexusiq.config import Settings
from nexusiq.core.security import verify_api_auth
from nexusiq.mcp_clients.manager import OlistMCPClientManager

router = APIRouter(prefix="/metrics", tags=["metrics"])


@router.get("/overview")
async def get_metrics_overview(
    request: Request,
    refresh: bool = False,
) -> dict[str, Any]:
    """Return 2018 monthly GMV/AOV trends and state delivery metrics for UI charts."""
    settings: Settings = request.app.state.settings
    verify_api_auth(request, settings)

    manager: OlistMCPClientManager | None = getattr(request.app.state, "mcp_manager", None)
    if manager is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="MCP client manager is unavailable.",
        )

    ttl = settings.metrics_cache_ttl_seconds
    cached: tuple[float, dict[str, Any]] | None = getattr(
        request.app.state, "metrics_overview_cache", None
    )
    if not refresh and ttl > 0 and cached is not None:
        cached_at, cached_payload = cached
        if (time.monotonic() - cached_at) < ttl:
            return cached_payload

    trend, delivery = await asyncio.gather(
        manager.call_tool(
            "get_monthly_revenue_trend",
            {"start_month": "2018-01", "end_month": "2018-08"},
        ),
        manager.call_tool(
            "get_delivery_performance_by_state",
            {"min_orders": 500},
        ),
    )
    payload = {
        "monthly_trend": trend.get("months", []),
        "delivery_by_state": delivery.get("states", [])[:10],
    }
    if ttl > 0:
        request.app.state.metrics_overview_cache = (time.monotonic(), payload)
    return payload
