"""Unit tests for Phase 7 ML pipeline, Phase 8 approvals/RBAC, and telemetry."""

from datetime import datetime, timedelta

import numpy as np
import pandas as pd
import pytest

from nexusiq.core.approvals import (
    AuthorizationError,
    compute_action_hash,
    verify_approver_role,
)
from nexusiq.core.telemetry import configure_telemetry, trace_span
from nexusiq.ml.delivery_risk import train_and_evaluate_delivery_risk


def test_compute_action_hash_is_canonical_and_tamper_evident() -> None:
    """Key ordering does not change SHA-256 hash, but value changes invalidate it."""
    h1 = compute_action_hash("issue_notice", "seller_1", {"b": 2, "a": 1})
    h2 = compute_action_hash("issue_notice", "seller_1", {"a": 1, "b": 2})
    h3 = compute_action_hash("issue_notice", "seller_1", {"a": 1, "b": 99})
    assert h1 == h2
    assert h1 != h3


def test_verify_approver_role_blocks_non_approvers() -> None:
    """Only ops_manager/admin roles pass backend RBAC check."""
    verify_approver_role("ops_manager")
    verify_approver_role("admin")
    with pytest.raises(AuthorizationError):
        verify_approver_role("analyst")
    with pytest.raises(AuthorizationError):
        verify_approver_role("viewer")


def test_train_and_evaluate_delivery_risk_on_synthetic_frame() -> None:
    """ML pipeline trains, evaluates ROC-AUC/PR-AUC, and ranks feature drivers."""
    rng = np.random.default_rng(42)
    n = 160
    start = datetime(2018, 1, 1)
    dates = [start + timedelta(days=int(i * 1.5)) for i in range(n)]
    same_state = rng.integers(0, 2, size=n)
    window = rng.uniform(5.0, 30.0, size=n)
    late = ((same_state == 0) & (window < 15.0)).astype(int)

    df = pd.DataFrame(
        {
            "order_id": [f"ord_{i}" for i in range(n)],
            "order_purchase_timestamp": pd.to_datetime(dates),
            "customer_state": np.where(same_state == 1, "SP", "MA"),
            "seller_state": ["SP"] * n,
            "total_price": rng.uniform(30.0, 400.0, size=n),
            "total_freight": rng.uniform(10.0, 80.0, size=n),
            "freight_ratio": rng.uniform(0.05, 0.5, size=n),
            "total_weight_g": rng.uniform(200.0, 5000.0, size=n),
            "item_count": rng.integers(1, 4, size=n),
            "estimated_window_days": window,
            "same_state": same_state,
            "is_late": late,
        }
    )

    artifacts = train_and_evaluate_delivery_risk(df)
    assert artifacts.metrics["train_rows"] > 0
    assert artifacts.metrics["test_rows"] > 0
    assert 0.0 <= artifacts.metrics["roc_auc"] <= 1.0
    assert len(artifacts.top_drivers) > 0
    assert len(artifacts.high_risk_orders) == 10


def test_telemetry_creates_spans_cleanly() -> None:
    """OpenTelemetry tracer initializes and wraps spans without errors."""
    configure_telemetry("nexusiq-test")
    with trace_span("unit.test.span", component="ml") as span:
        assert span is not None
