"""Deterministic statistical decomposition, anomaly detection, and SLA policy checks."""

from __future__ import annotations

import math
import re
from datetime import date
from typing import Any

import numpy as np
import psycopg
from scipy import stats

from nexusiq.config import Settings

_MONTH_RE = re.compile(r"^(\d{4})-(0[1-9]|1[0-2])$")


def _month_bounds(month: str) -> tuple[str, str]:
    match = _MONTH_RE.match(month)
    if match is None:
        raise ValueError(f"Month must be formatted as YYYY-MM, got {month!r}")
    year, mon = int(match.group(1)), int(match.group(2))
    start = date(year, mon, 1)
    end = date(year + 1, 1, 1) if mon == 12 else date(year, mon + 1, 1)
    return start.isoformat(), end.isoformat()


def decompose_revenue_variance(
    monthly_rows: list[dict[str, Any]],
    baseline_month: str,
    target_month: str,
) -> dict[str, Any]:
    """Decompose GMV variance into Order Volume Effect vs. AOV Mix Effect (POL-REV-04)."""
    by_month = {str(r["month"]): r for r in monthly_rows}
    base = by_month.get(baseline_month)
    targ = by_month.get(target_month)
    if base is None or targ is None:
        return {
            "available": False,
            "reason": f"Missing monthly metrics for {baseline_month} or {target_month}.",
        }

    base_orders = float(base["orders"])
    targ_orders = float(targ["orders"])
    base_gmv = float(base["gmv_brl"])
    targ_gmv = float(targ["gmv_brl"])
    base_aov = float(base["aov_brl"])
    targ_aov = float(targ["aov_brl"])

    delta_gmv = targ_gmv - base_gmv
    delta_pct = (delta_gmv / base_gmv * 100.0) if base_gmv else 0.0
    delta_orders = targ_orders - base_orders
    delta_aov = targ_aov - base_aov

    # Exact two-factor variance decomposition:
    # delta_GMV = (delta_orders * base_aov) + (targ_orders * delta_aov)
    volume_effect = delta_orders * base_aov
    aov_mix_effect = targ_orders * delta_aov

    # Z-score of target_month GMV relative to earlier months in the series
    prior_gmvs = [
        float(r["gmv_brl"])
        for r in monthly_rows
        if str(r["month"]) < target_month
    ]
    z_score: float | None = None
    if len(prior_gmvs) >= 3:
        mean_gmv = float(np.mean(prior_gmvs))
        std_gmv = float(np.std(prior_gmvs, ddof=1))
        if std_gmv > 0:
            z_score = round((targ_gmv - mean_gmv) / std_gmv, 3)

    return {
        "available": True,
        "baseline_month": baseline_month,
        "target_month": target_month,
        "baseline_gmv_brl": round(base_gmv, 2),
        "target_gmv_brl": round(targ_gmv, 2),
        "delta_gmv_brl": round(delta_gmv, 2),
        "delta_gmv_pct": round(delta_pct, 2),
        "baseline_orders": int(base_orders),
        "target_orders": int(targ_orders),
        "delta_orders": int(delta_orders),
        "baseline_aov_brl": round(base_aov, 2),
        "target_aov_brl": round(targ_aov, 2),
        "delta_aov_brl": round(delta_aov, 2),
        "volume_effect_brl": round(volume_effect, 2),
        "aov_mix_effect_brl": round(aov_mix_effect, 2),
        "prior_months_z_score": z_score,
        "pol_rev_04_triggered": delta_pct <= -3.0,
    }


def evaluate_delivery_sla_breaches(state_rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Identify regional SLA violations against POL-SLA-01 and POL-LOG-02 thresholds."""
    corridor_breaches: list[dict[str, Any]] = []
    handoff_breaches: list[dict[str, Any]] = []

    for row in state_rows:
        late_pct = float(row.get("late_pct") or 0.0)
        handoff_days = float(row.get("avg_seller_handoff_days") or 0.0)
        transit_days = float(row.get("avg_carrier_transit_days") or 0.0)
        orders = int(row.get("delivered_orders") or 0)

        if orders >= 500 and (late_pct > 12.0 or transit_days > 12.0):
            corridor_breaches.append(
                {
                    "state": row["customer_state"],
                    "delivered_orders": orders,
                    "late_pct": late_pct,
                    "avg_carrier_transit_days": transit_days,
                    "avg_review_score": float(row.get("avg_review_score") or 0.0),
                    "policy": "POL-LOG-02",
                }
            )
        if handoff_days > 2.0:
            handoff_breaches.append(
                {
                    "state": row["customer_state"],
                    "avg_seller_handoff_days": handoff_days,
                    "policy": "POL-SLA-01",
                }
            )

    return {
        "pol_log_02_corridor_breaches": corridor_breaches,
        "pol_sla_01_handoff_breach_count": len(handoff_breaches),
        "pol_sla_01_sample_breaches": handoff_breaches[:5],
    }


def run_welch_ttest_order_values(
    settings: Settings,
    baseline_month: str,
    target_month: str,
) -> dict[str, Any]:
    """Run Welch's t-test on per-order GMV between two YYYY-MM months using readonly DB."""
    base_start, base_end = _month_bounds(baseline_month)
    targ_start, targ_end = _month_bounds(target_month)
    sql = """
        SELECT
            TO_CHAR(DATE_TRUNC('month', o.order_purchase_timestamp), 'YYYY-MM') AS month,
            SUM(oi.price + oi.freight_value)::double precision AS order_gmv
        FROM orders o
        JOIN order_items oi ON o.order_id = oi.order_id
        WHERE o.order_status NOT IN ('canceled', 'unavailable')
          AND (
              (o.order_purchase_timestamp >= %s::timestamp
               AND o.order_purchase_timestamp < %s::timestamp)
              OR
              (o.order_purchase_timestamp >= %s::timestamp
               AND o.order_purchase_timestamp < %s::timestamp)
          )
        GROUP BY o.order_id, 1
    """
    with psycopg.connect(settings.readonly_database_dsn) as conn:
        with conn.cursor() as cur:
            cur.execute("SET TRANSACTION READ ONLY")
            cur.execute("SET LOCAL statement_timeout = 5000")
            cur.execute(sql, (base_start, base_end, targ_start, targ_end))
            rows = cur.fetchall()

    base_vals = [float(r[1]) for r in rows if r[0] == baseline_month]
    targ_vals = [float(r[1]) for r in rows if r[0] == target_month]
    if len(base_vals) < 10 or len(targ_vals) < 10:
        return {"tested": False, "reason": "Insufficient sample size for t-test."}

    t_stat, p_val = stats.ttest_ind(targ_vals, base_vals, equal_var=False)
    p_clean = 0.0 if math.isnan(float(p_val)) else float(p_val)
    t_clean = 0.0 if math.isnan(float(t_stat)) else float(t_stat)

    return {
        "tested": True,
        "baseline_n": len(base_vals),
        "target_n": len(targ_vals),
        "baseline_mean_gmv": round(float(np.mean(base_vals)), 2),
        "target_mean_gmv": round(float(np.mean(targ_vals)), 2),
        "t_statistic": round(t_clean, 4),
        "p_value": round(p_clean, 6),
        "statistically_significant_05": p_clean < 0.05,
    }
