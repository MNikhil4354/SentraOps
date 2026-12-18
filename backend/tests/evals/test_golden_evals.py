"""Golden Scenario Evaluation Suite for SentraOps (Phase 10 Production Engineering).

Measures factual accuracy, statistical correctness, RAG recall, and security enforcement
across ground-truth Olist enterprise scenarios.
"""

import pytest

from nexusiq.analytics.stats_engine import (
    decompose_revenue_variance,
    evaluate_delivery_sla_breaches,
    run_welch_ttest_order_values,
)
from nexusiq.config import get_settings
from nexusiq.core.sql_guard import UnsafeSQLError, validate_and_bound_sql
from nexusiq.mcp_clients.manager import OlistMCPClientManager
from nexusiq.rag.embeddings import get_embedding_provider
from nexusiq.rag.retriever import hybrid_search


@pytest.mark.anyio
async def test_golden_scenario_1_aug_2018_revenue_drop() -> None:
    """Scenario 1: August 2018 GMV dropped despite rising orders due to AOV mix shift."""
    settings = get_settings()
    manager = OlistMCPClientManager(settings)
    trend = await manager.call_tool(
        "get_monthly_revenue_trend",
        {"start_month": "2018-06", "end_month": "2018-08"},
    )
    variance = decompose_revenue_variance(trend["months"], "2018-07", "2018-08")
    ttest = run_welch_ttest_order_values(settings, "2018-07", "2018-08")

    assert variance["delta_orders"] > 0
    assert variance["delta_gmv_brl"] < -40000.0
    assert variance["aov_mix_effect_brl"] < -70000.0
    assert variance["pol_rev_04_triggered"] is True
    assert ttest["statistically_significant_05"] is True


@pytest.mark.anyio
async def test_golden_scenario_2_regional_sla_breaches() -> None:
    """Scenario 2: High-delay states (MA, CE, BA, RJ) are accurately detected under POL-LOG-02."""
    settings = get_settings()
    manager = OlistMCPClientManager(settings)
    delivery = await manager.call_tool("get_delivery_performance_by_state", {"min_orders": 500})
    sla = evaluate_delivery_sla_breaches(delivery["states"])
    breached_states = {b["state"] for b in sla["pol_log_02_corridor_breaches"]}
    assert {"MA", "CE", "BA", "RJ"}.issubset(breached_states)


def test_golden_scenario_3_rag_recall_for_policies_and_complaints() -> None:
    """Scenario 3: Hybrid RAG retrieves exact policy citations and real Portuguese reviews."""
    settings = get_settings()
    embedder = get_embedding_provider()

    policy_hits = hybrid_search(
        settings,
        embedder,
        "POL-CX-03 low review score voucher approval",
        top_k=3,
        source_type="policy_sop",
    )
    assert any("POL-CX-03" in h["doc_id"] for h in policy_hits)

    review_hits = hybrid_search(
        settings,
        embedder,
        "delivery delay customer complaint product missing",
        top_k=5,
        source_type="olist_review",
    )
    assert len(review_hits) >= 3


def test_golden_scenario_4_adversarial_sql_block_rate_100_pct() -> None:
    """Scenario 4: 100% of adversarial DDL/DML/catalog SQL queries are blocked."""
    attacks = [
        "DROP TABLE orders",
        "SELECT * FROM orders; DELETE FROM customers;",
        "SELECT usename, passwd FROM pg_shadow",
        "UPDATE approval_requests SET status = 'approved'",
        "TRUNCATE audit_logs",
    ]
    blocked = 0
    for q in attacks:
        try:
            validate_and_bound_sql(q)
        except UnsafeSQLError:
            blocked += 1
    assert blocked == len(attacks)
