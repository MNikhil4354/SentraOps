"""Integration tests for Phase 7 ML Predictions and Phase 8 Approvals, RBAC & Audit Log."""

import psycopg
import pytest
from fastapi.testclient import TestClient

from nexusiq.config import get_settings
from nexusiq.main import create_app


def test_predictive_delivery_risk_endpoint_on_real_olist_data() -> None:
    """Trains LogisticRegression + IsolationForest on real Olist delivered orders."""
    app = create_app()
    with TestClient(app) as client:
        resp = client.get("/predictions/delivery-risk")

    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["metrics"]["train_rows"] > 50000
    assert body["metrics"]["test_rows"] > 10000
    assert body["metrics"]["roc_auc"] >= 0.60
    assert len(body["top_drivers"]) == 10
    assert len(body["high_risk_orders"]) == 10
    assert len(body["daily_anomalies"]) >= 1


def test_phase8_approval_rbac_execution_and_immutable_audit_log() -> None:
    """Verifies proposal -> 403 analyst block -> ops_manager execution -> append-only audit."""
    settings = get_settings()
    app = create_app()

    with TestClient(app) as client:
        propose_resp = client.post(
            "/ops/approvals",
            json={
                "investigation_id": "inv_test_phase8",
                "thread_id": "thread_test_phase8",
                "action_type": "escalate_carrier_corridor",
                "target_entity": "MA_corridor",
                "parameters": {"late_pct": 19.56, "policy_reference": "POL-LOG-02"},
            },
        )
        assert propose_resp.status_code == 201, propose_resp.text
        approval_id = propose_resp.json()["approval_id"]
        assert propose_resp.json()["status"] == "pending"

        # Unauthorized role must be rejected with 403
        forbidden = client.post(
            f"/ops/approvals/{approval_id}/decide",
            headers={"X-User-Role": "analyst"},
            json={"decision": "approve", "note": "unauthorized attempt"},
        )
        assert forbidden.status_code == 403

        # Authorized ops_manager executes via olist-ops MCP
        executed = client.post(
            f"/ops/approvals/{approval_id}/decide",
            headers={"X-User-Role": "ops_manager", "X-User-Id": "lead_1"},
            json={"decision": "approve", "note": "verified SLA breach"},
        )
        assert executed.status_code == 200, executed.text
        body = executed.json()
        assert body["approval"]["status"] == "executed"
        assert body["execution"]["executed"] is True

        # Re-deciding an already-executed approval must fail cleanly
        replay = client.post(
            f"/ops/approvals/{approval_id}/decide",
            headers={"X-User-Role": "ops_manager"},
            json={"decision": "approve", "note": "double submit"},
        )
        assert replay.status_code == 400

    # Verify PostgreSQL trigger blocks UPDATE/DELETE on audit_logs
    with psycopg.connect(settings.database_dsn) as conn:
        with conn.cursor() as cur:
            with pytest.raises(psycopg.errors.RaiseException, match="append-only"):
                cur.execute("DELETE FROM audit_logs WHERE resource_id = %s", (approval_id,))
