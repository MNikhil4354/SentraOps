"""Predictive ML and Anomaly Detection API endpoints."""

from __future__ import annotations

from dataclasses import asdict
from typing import Any

import anyio
from fastapi import APIRouter, Request

from nexusiq.config import Settings
from nexusiq.core.security import enforce_rate_limit, verify_api_auth
from nexusiq.core.telemetry import trace_span
from nexusiq.ml.delivery_risk import (
    DeliveryRiskArtifacts,
    fetch_order_ml_frame,
    train_and_evaluate_delivery_risk,
)

router = APIRouter(prefix="/predictions", tags=["predictions"])


def _compute_delivery_risk(settings: Settings) -> DeliveryRiskArtifacts:
    df = fetch_order_ml_frame(settings)
    return train_and_evaluate_delivery_risk(df)


@router.get("/delivery-risk")
async def get_delivery_risk_predictions(
    request: Request,
    refresh: bool = False,
) -> dict[str, Any]:
    """Train/serve out-of-time late delivery risk predictions, feature drivers, and anomalies."""
    settings: Settings = request.app.state.settings
    verify_api_auth(request, settings)
    if refresh:
        enforce_rate_limit(
            request,
            settings,
            bucket="ml_refresh",
            limit=settings.rate_limit_investigations_per_min,
        )

    cached: DeliveryRiskArtifacts | None = getattr(
        request.app.state, "delivery_risk_cache", None
    )
    if cached is not None and not refresh:
        return asdict(cached)

    with trace_span("ml.delivery_risk.train_and_score", refresh=refresh):
        artifacts = await anyio.to_thread.run_sync(_compute_delivery_risk, settings)
    request.app.state.delivery_risk_cache = artifacts
    return asdict(artifacts)
