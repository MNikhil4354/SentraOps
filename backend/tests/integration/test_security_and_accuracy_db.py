"""Live PostgreSQL integration tests for numerical accuracy, tamper protection, and ops MCP."""

from __future__ import annotations

import json

import psycopg
import pytest
from fastapi.testclient import TestClient

from nexusiq.analytics.stats_engine import decompose_revenue_variance
from nexusiq.config import get_settings
from nexusiq.main import create_app
from nexusiq.mcp_clients.manager import OPS_SERVER_SCRIPT, OlistMCPClientManager


@pytest.mark.anyio
async def test_numerical_accuracy_matches_raw_postgres_totals() -> None:
    """MCP revenue trend and variance decomposition match direct SQL sums to the cent."""
    settings = get_settings()
    manager = OlistMCPClientManager(settings)
    trend = await manager.call_tool(
        "get_monthly_revenue_trend",
        {"start_month": "2018-07", "end_month": "2018-08"},
    )
    months = {m["month"]: m for m in trend["months"]}

    sql = """
        SELECT
            TO_CHAR(DATE_TRUNC('month', o.order_purchase_timestamp), 'YYYY-MM') AS month,
            COUNT(DISTINCT o.order_id) AS orders,
            ROUND(SUM(oi.price + oi.freight_value), 2)::double precision AS gmv_brl
        FROM orders o
        JOIN order_items oi ON o.order_id = oi.order_id
        WHERE o.order_status NOT IN ('canceled', 'unavailable')
          AND o.order_purchase_timestamp >= '2018-07-01'::timestamp
          AND o.order_purchase_timestamp < '2018-09-01'::timestamp
        GROUP BY 1
        ORDER BY 1
    """
    with psycopg.connect(settings.readonly_database_dsn) as conn:
        with conn.cursor() as cur:
            cur.execute(sql)
            raw_rows = {row[0]: {"orders": int(row[1]), "gmv_brl": float(row[2])} for row in cur}

    assert months["2018-07"]["orders"] == raw_rows["2018-07"]["orders"]
    assert months["2018-08"]["orders"] == raw_rows["2018-08"]["orders"]
    assert months["2018-07"]["gmv_brl"] == pytest.approx(raw_rows["2018-07"]["gmv_brl"], abs=0.01)
    assert months["2018-08"]["gmv_brl"] == pytest.approx(raw_rows["2018-08"]["gmv_brl"], abs=0.01)

    variance = decompose_revenue_variance(trend["months"], "2018-07", "2018-08")
    expected_delta = round(raw_rows["2018-08"]["gmv_brl"] - raw_rows["2018-07"]["gmv_brl"], 2)
    assert variance["delta_gmv_brl"] == pytest.approx(expected_delta, abs=0.02)


@pytest.mark.anyio
async def test_missing_month_returns_unavailable_without_fabrication() -> None:
    """Querying an out-of-range month yields empty series and available=False."""
    settings = get_settings()
    manager = OlistMCPClientManager(settings)
    trend = await manager.call_tool(
        "get_monthly_revenue_trend",
        {"start_month": "2099-01", "end_month": "2099-02"},
    )
    assert trend["months"] == []
    variance = decompose_revenue_variance(trend["months"], "2099-01", "2099-02")
    assert variance["available"] is False


@pytest.mark.anyio
async def test_parameter_tampering_triggers_409_and_olist_ops_blocks_unapproved() -> None:
    """Tampering approval parameters in DB fails SHA-256 verification; ops MCP blocks pending."""
    settings = get_settings()
    app = create_app()
    ops_mgr = OlistMCPClientManager(settings, server_script=OPS_SERVER_SCRIPT)

    with TestClient(app) as client:
        proposed = client.post(
            "/ops/approvals",
            json={
                "investigation_id": "inv_tamper_test",
                "thread_id": "thread_tamper_test",
                "action_type": "issue_seller_sla_notice",
                "target_entity": "seller_tamper_test",
                "parameters": {"amount_brl": 50, "policy_reference": "POL-SLA-01"},
            },
        )
        assert proposed.status_code == 201
        approval_id = proposed.json()["approval_id"]
        idempotency_key = proposed.json()["idempotency_key"]

        # Direct MCP call to olist-ops for a still-pending approval must be denied
        with pytest.raises(RuntimeError, match="MCP tool execution failed"):
            await ops_mgr.call_tool(
                "execute_approved_intervention",
                {
                    "approval_id": approval_id,
                    "action_type": "issue_seller_sla_notice",
                    "target_entity": "seller_tamper_test",
                    "parameters_json": json.dumps({"amount_brl": 50}),
                    "idempotency_key": idempotency_key,
                },
            )

        # Simulate parameter tampering in DB without updating parameter_hash
        tampered_params = '{"amount_brl": 999999, "policy_reference": "POL-SLA-01"}'
        with psycopg.connect(settings.database_dsn) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    UPDATE approval_requests
                    SET parameters = %s::jsonb
                    WHERE approval_id = %s
                    """,
                    (tampered_params, approval_id),
                )
            conn.commit()

        tampered = client.post(
            f"/ops/approvals/{approval_id}/decide",
            headers={"X-User-Role": "ops_manager", "X-User-Id": "lead_sec"},
            json={"decision": "approve", "note": "attempting approval on tampered params"},
        )
        assert tampered.status_code == 409
        assert "Parameter hash mismatch" in tampered.json()["detail"]
