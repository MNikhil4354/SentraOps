"""Unit tests for the LangGraph Investigation Engine (offline deterministic mocks)."""

from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from langgraph.checkpoint.memory import InMemorySaver

from nexusiq.agents.investigation_graph import InvestigationState, build_investigation_graph
from nexusiq.agents.schemas import (
    HypothesisItem,
    InvestigationPlan,
    InvestigationReport,
    RecommendationItem,
)
from nexusiq.config import Settings
from nexusiq.llm.gateway import LLMGateway


class _FakeStructuredRunnable:
    def __init__(self, schema: type[Any], responses: list[Any]) -> None:
        self.schema = schema
        self.responses = responses

    async def ainvoke(self, _messages: Any) -> Any:
        return self.responses.pop(0)


class _FakeChatModel:
    def __init__(self, plan_responses: list[Any], report_responses: list[Any]) -> None:
        self.plan_responses = plan_responses
        self.report_responses = report_responses

    def with_structured_output(self, schema: type[Any]) -> _FakeStructuredRunnable:
        if schema is InvestigationPlan:
            return _FakeStructuredRunnable(schema, self.plan_responses)
        return _FakeStructuredRunnable(schema, self.report_responses)


def _sample_report(*, needs_follow_up: bool = False) -> InvestigationReport:
    return InvestigationReport(
        executive_summary="August 2018 GMV fell 4.12% despite +188 orders due to AOV drop.",
        root_causes=["AOV mix shifted downward across key categories"],
        hypotheses=[
            HypothesisItem(
                statement="Order volume fell",
                status="refuted",
                supporting_evidence=["Orders grew +188 from 6233 to 6421"],
                confidence=0.95,
            ),
            HypothesisItem(
                statement="AOV mix declined significantly",
                status="supported",
                supporting_evidence=["AOV fell from 166.82 to 155.27 BRL (p < 0.05)"],
                confidence=0.92,
            ),
        ],
        estimated_business_impact="-42,810.07 BRL monthly GMV impact",
        missing_data_and_uncertainties=["No product COGS or warehouse stockout ledger in Olist"],
        recommendations=[
            RecommendationItem(
                title="Audit category pricing & freight mix",
                action_type="category_promo_review",
                requires_human_approval=True,
                expected_impact="Recover 2-3% AOV",
                policy_reference="POL-REV-04",
            )
        ],
        citations=["policy:POL-REV-04-aov-pricing-monitoring#c0"],
        needs_follow_up_sql=needs_follow_up,
        follow_up_sql_query=(
            "SELECT payment_type, COUNT(*) FROM order_payments GROUP BY 1"
            if needs_follow_up
            else None
        ),
    )


@pytest.mark.anyio
async def test_investigation_graph_runs_cyclic_followup_and_checkpoints() -> None:
    """Verify full graph execution including bounded follow_up_sql -> synthesize loop."""
    fake_plan = InvestigationPlan(
        question_type="revenue_variance",
        baseline_month="2018-07",
        target_month="2018-08",
        trend_start_month="2018-06",
        rag_queries=["POL-REV-04 GMV AOV decline"],
        rationale="Compare August vs July GMV and AOV drivers.",
    )
    fake_llm = _FakeChatModel(
        plan_responses=[fake_plan],
        report_responses=[
            _sample_report(needs_follow_up=True),
            _sample_report(needs_follow_up=False),
        ],
    )
    gateway = LLMGateway(Settings(), override_model=fake_llm)  # type: ignore[arg-type]

    fake_mcp = MagicMock()
    fake_mcp.call_tool = AsyncMock(
        side_effect=[
            {
                "months": [
                    {"month": "2018-07", "orders": 6233, "gmv_brl": 1039783.58, "aov_brl": 166.82},
                    {"month": "2018-08", "orders": 6421, "gmv_brl": 996973.51, "aov_brl": 155.27},
                ]
            },
            {"drivers": [{"category": "health_beauty", "delta_gmv_brl": -15000.0}]},
            {"states": [{"customer_state": "RJ", "delivered_orders": 12420, "late_pct": 13.48}]},
            {
                "hits": [
                    {
                        "chunk_id": "policy:POL-REV-04#c0",
                        "source_type": "policy_sop",
                        "title": "POL-REV-04",
                        "metadata": {},
                        "content": "Decompose GMV into volume and AOV.",
                    }
                ]
            },
            {"hits": []},
            {"row_count": 4, "rows": [{"payment_type": "credit_card", "count": 76000}]},
        ]
    )

    checkpointer = InMemorySaver()
    graph = build_investigation_graph(
        settings=Settings(),
        llm_gateway=gateway,
        mcp_manager=fake_mcp,
        checkpointer=checkpointer,
    )

    initial_state: InvestigationState = {
        "question": "Why did revenue decrease this month?",
        "tenant_id": "olist_default",
        "as_of_date": "2018-08-31",
        "plan": {},
        "sql_evidence": {},
        "rag_evidence": [],
        "analytics_summary": {},
        "follow_up_evidence": [],
        "report": {},
        "iterations": 0,
        "trace_steps": [],
    }

    with patch(
        "nexusiq.agents.investigation_graph.run_welch_ttest_order_values",
        return_value={"tested": True, "p_value": 0.0012, "statistically_significant_05": True},
    ):
        final_state = await graph.ainvoke(
            initial_state,
            config={"configurable": {"thread_id": "test-thread-1"}},
        )

    assert final_state["iterations"] == 1
    assert len(final_state["follow_up_evidence"]) == 1
    assert final_state["analytics_summary"]["revenue_decomposition"]["pol_rev_04_triggered"] is True
    assert final_state["report"]["citations"] == ["policy:POL-REV-04-aov-pricing-monitoring#c0"]
    assert any("follow_up_sql_node" in step for step in final_state["trace_steps"])
