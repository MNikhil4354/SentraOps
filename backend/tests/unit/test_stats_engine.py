"""Unit tests for deterministic revenue decomposition and SLA policy analytics."""

from nexusiq.analytics.stats_engine import (
    decompose_revenue_variance,
    evaluate_delivery_sla_breaches,
)
from nexusiq.config import Settings
from nexusiq.llm.gateway import LLMConfigurationError, LLMGateway


def test_decompose_revenue_variance_separates_volume_and_aov_effects() -> None:
    """Volume rise paired with GMV decline shows positive volume and negative AOV mix."""
    monthly = [
        {"month": "2018-04", "orders": 6919, "gmv_brl": 1156248.89, "aov_brl": 167.11},
        {"month": "2018-05", "orders": 6833, "gmv_brl": 1145686.46, "aov_brl": 167.67},
        {"month": "2018-06", "orders": 6145, "gmv_brl": 1020381.90, "aov_brl": 166.05},
        {"month": "2018-07", "orders": 6233, "gmv_brl": 1039783.58, "aov_brl": 166.82},
        {"month": "2018-08", "orders": 6421, "gmv_brl": 996973.51, "aov_brl": 155.27},
    ]
    res = decompose_revenue_variance(monthly, "2018-07", "2018-08")
    assert res["available"] is True
    assert res["delta_orders"] == 188
    assert res["volume_effect_brl"] > 0
    assert res["aov_mix_effect_brl"] < 0
    assert res["pol_rev_04_triggered"] is True
    assert res["prior_months_z_score"] is not None


def test_evaluate_delivery_sla_breaches_flags_pol_log_02_and_sla_01() -> None:
    """High late_pct or seller handoff lag triggers the corresponding policy flags."""
    states = [
        {
            "customer_state": "RJ",
            "delivered_orders": 12420,
            "late_pct": 13.48,
            "avg_seller_handoff_days": 2.4,
            "avg_carrier_transit_days": 11.2,
            "avg_review_score": 3.96,
        },
        {
            "customer_state": "SP",
            "delivered_orders": 40000,
            "late_pct": 5.8,
            "avg_seller_handoff_days": 1.8,
            "avg_carrier_transit_days": 5.1,
            "avg_review_score": 4.25,
        },
    ]
    res = evaluate_delivery_sla_breaches(states)
    assert len(res["pol_log_02_corridor_breaches"]) == 1
    assert res["pol_log_02_corridor_breaches"][0]["state"] == "RJ"
    assert res["pol_sla_01_handoff_breach_count"] == 1


def test_llm_gateway_requires_real_gemini_key() -> None:
    """Placeholder or empty GEMINI_API_KEY fails fast with clear configuration error."""
    gateway = LLMGateway(Settings(gemini_api_key="your-gemini-api-key-here"))
    try:
        gateway.get_model("fast")
        raise AssertionError("Expected LLMConfigurationError")
    except LLMConfigurationError as exc:
        assert "GEMINI_API_KEY" in str(exc)
