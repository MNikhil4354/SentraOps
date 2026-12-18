"""Integration test for LangGraph Investigation with live PostgresSaver, MCP, and SciPy."""

from typing import Any
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver

from nexusiq.agents.schemas import (
    HypothesisItem,
    InvestigationPlan,
    InvestigationReport,
    RecommendationItem,
)
from nexusiq.config import get_settings
from nexusiq.llm.gateway import LLMGateway
from nexusiq.main import create_app


class _DeterministicRunnable:
    def __init__(self, response: Any) -> None:
        self.response = response

    async def ainvoke(self, _messages: Any) -> Any:
        return self.response


class _DeterministicModel:
    def with_structured_output(self, schema: type[Any]) -> _DeterministicRunnable:
        if schema is InvestigationPlan:
            return _DeterministicRunnable(
                InvestigationPlan(
                    question_type="revenue_variance",
                    baseline_month="2018-07",
                    target_month="2018-08",
                    trend_start_month="2018-05",
                    rag_queries=["POL-REV-04 GMV AOV decline", "late delivery complaint"],
                    rationale="Decompose July vs August 2018 GMV and check review evidence.",
                )
            )
        return _DeterministicRunnable(
            InvestigationReport(
                executive_summary="August 2018 GMV declined despite higher order count.",
                root_causes=["Average Order Value dropped statistically significantly"],
                hypotheses=[
                    HypothesisItem(
                        statement="AOV declined in August 2018",
                        status="supported",
                        supporting_evidence=["Welch t-test p < 0.05"],
                        confidence=0.9,
                    )
                ],
                estimated_business_impact="-42,810.07 BRL vs July 2018",
                missing_data_and_uncertainties=["No product margin/COGS table in Olist"],
                recommendations=[
                    RecommendationItem(
                        title="Review high-ticket category mix shift",
                        action_type="category_mix_audit",
                        requires_human_approval=True,
                        expected_impact="Stabilize AOV",
                        policy_reference="POL-REV-04",
                    )
                ],
                citations=["policy:POL-REV-04-aov-pricing-monitoring#c0"],
                needs_follow_up_sql=False,
            )
        )


@pytest.mark.anyio
async def test_investigation_endpoint_persists_checkpoints_and_report() -> None:
    """Runs POST /investigations against live Postgres, MCP, Hybrid RAG, and Welch t-test."""
    settings = get_settings()
    app = create_app()

    # Override only the LLM model to keep CI deterministic; DB, MCP, RAG, and SciPy are 100% live
    with TestClient(app) as client:
        app.state.llm_gateway = LLMGateway(
            settings,
            override_model=_DeterministicModel(),  # type: ignore[arg-type]
        )
        resp = client.post(
            "/investigations",
            json={"question": "Why did revenue decrease in August 2018?"},
        )
        assert resp.status_code == 201, resp.text
        data = resp.json()
        inv_id = data["investigation_id"]
        thread_id = data["thread_id"]

        assert data["analytics_summary"]["revenue_decomposition"]["available"] is True
        assert data["analytics_summary"]["welch_order_value_ttest"]["tested"] is True
        assert len(data["trace_steps"]) >= 4

        fetch_resp = client.get(f"/investigations/{inv_id}")
        assert fetch_resp.status_code == 200
        assert fetch_resp.json()["investigation_id"] == inv_id

    # Verify LangGraph actually wrote checkpoints into PostgreSQL
    async with AsyncPostgresSaver.from_conn_string(settings.database_dsn) as saver:
        checkpoints = [c async for c in saver.alist({"configurable": {"thread_id": thread_id}})]
        assert len(checkpoints) >= 1


def test_investigation_returns_503_when_api_key_placeholder() -> None:
    """Real LLMGateway rejects placeholder API key cleanly without crashing."""
    settings = get_settings()
    settings_copy = settings.model_copy(update={"gemini_api_key": "your-gemini-api-key-here"})
    with patch("nexusiq.main.get_settings", return_value=settings_copy):
        app = create_app()
        with TestClient(app) as client:
            app.state.llm_gateway = LLMGateway(settings_copy)
            resp = client.post(
                "/investigations",
                json={"question": "Why did revenue drop?"},
            )
    assert resp.status_code == 503
    assert "GEMINI_API_KEY" in resp.json()["detail"]
