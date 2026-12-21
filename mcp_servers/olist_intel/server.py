"""Isolated Read-Only Enterprise Intelligence MCP Server for Olist data.

Supports both stdio (local subprocess) and streamable-http (networked/container) transports.
CRITICAL: Never print to stdout when running over stdio; stdout carries JSON-RPC frames.
"""

from __future__ import annotations

import argparse
import re
from datetime import date
from decimal import Decimal
from typing import Any, cast

import psycopg
from mcp.server import MCPServer
from psycopg.rows import dict_row

from nexusiq.config import Settings, get_settings
from nexusiq.core.sql_guard import execute_readonly_sql

MONTH_PATTERN = re.compile(r"^(\d{4})-(0[1-9]|1[0-2])$")

mcp = MCPServer("olist-intel")


def _json_safe(value: Any) -> Any:
    """Convert Decimal and date/datetime objects to JSON-serializable primitives."""
    if isinstance(value, Decimal):
        return float(value)
    if hasattr(value, "isoformat"):
        return value.isoformat()
    if isinstance(value, list):
        return [_json_safe(item) for item in value]
    if isinstance(value, dict):
        return {k: _json_safe(v) for k, v in value.items()}
    return value


def _validate_month(month: str) -> str:
    if not MONTH_PATTERN.match(month):
        raise ValueError(f"Month must be formatted as YYYY-MM, got {month!r}")
    return month


def _month_start_and_next(month: str) -> tuple[str, str]:
    """Return [month_start, next_month_start) ISO date strings for sargable SQL bounds."""
    match = MONTH_PATTERN.match(month)
    if match is None:
        raise ValueError(f"Month must be formatted as YYYY-MM, got {month!r}")
    year, mon = int(match.group(1)), int(match.group(2))
    start = date(year, mon, 1)
    next_month = date(year + 1, 1, 1) if mon == 12 else date(year, mon + 1, 1)
    return start.isoformat(), next_month.isoformat()


def _run_param_query(
    settings: Settings,
    sql: str,
    params: tuple[Any, ...],
    timeout_ms: int = 5000,
) -> list[dict[str, Any]]:
    """Execute a parameterized read-only SQL query via nexusiq_readonly."""
    with psycopg.connect(settings.readonly_database_dsn, row_factory=dict_row) as conn:
        with conn.cursor() as cur:
            cur.execute("SET TRANSACTION READ ONLY")
            cur.execute(f"SET LOCAL statement_timeout = {max(100, min(int(timeout_ms), 30000))}")
            cur.execute(sql, params)
            rows = cur.fetchall()
    return cast(list[dict[str, Any]], _json_safe(rows))


@mcp.resource("olist://schema/overview")
def get_schema_overview() -> str:
    """Catalog of Olist enterprise tables and canonical KPI definitions."""
    settings = get_settings()
    return (
        f"SentraOps Enterprise Schema Overview (Olist Real-World Dataset)\n"
        f"Reference Anchor Date (OLIST_AS_OF_DATE): {settings.olist_as_of_date.isoformat()}\n\n"
        "Core Tables (PostgreSQL, Read-Only):\n"
        "- orders (order_id, customer_id, order_status, order_purchase_timestamp,\n"
        "  order_approved_at, order_delivered_carrier_date,\n"
        "  order_delivered_customer_date, order_estimated_delivery_date)\n"
        "- order_items (order_id, order_item_id, product_id, seller_id,\n"
        "  shipping_limit_date, price, freight_value)\n"
        "- order_payments (order_id, payment_sequential, payment_type,\n"
        "  payment_installments, payment_value)\n"
        "- order_reviews (review_id, order_id, review_score, review_comment_title,\n"
        "  review_comment_message, review_creation_date, review_answer_timestamp)\n"
        "- customers (customer_id, customer_unique_id, customer_zip_code_prefix,\n"
        "  customer_city, customer_state)\n"
        "- sellers (seller_id, seller_zip_code_prefix, seller_city, seller_state)\n"
        "- products (product_id, product_category_name, product_name_length,\n"
        "  product_description_length, product_photos_qty, product_weight_g)\n"
        "- product_category_translation (product_category_name,\n"
        "  product_category_name_english)\n"
        "- geolocation (geolocation_zip_code_prefix, geolocation_lat,\n"
        "  geolocation_lng, geolocation_city, geolocation_state)\n\n"
        "Canonical KPI Definitions:\n"
        "- GMV: SUM(oi.price + oi.freight_value) excluding canceled/unavailable\n"
        "- Product Revenue: SUM(oi.price) excluding canceled/unavailable orders\n"
        "- AOV: GMV / COUNT(DISTINCT o.order_id)\n"
        "- Late Delivery: order_status = 'delivered' AND "
        "order_delivered_customer_date > order_estimated_delivery_date\n"
    )


@mcp.tool()
def get_monthly_revenue_trend(
    start_month: str = "2018-01",
    end_month: str = "2018-08",
) -> dict[str, Any]:
    """Get monthly orders, GMV (BRL), product revenue, freight, and AOV by YYYY-MM."""
    start = _validate_month(start_month)
    end = _validate_month(end_month)
    start_ts, _ = _month_start_and_next(start)
    _, end_exclusive_ts = _month_start_and_next(end)
    settings = get_settings()

    sql = """
        SELECT
            TO_CHAR(DATE_TRUNC('month', o.order_purchase_timestamp), 'YYYY-MM') AS month,
            COUNT(DISTINCT o.order_id) AS orders,
            ROUND(SUM(oi.price), 2) AS product_revenue_brl,
            ROUND(SUM(oi.freight_value), 2) AS freight_brl,
            ROUND(SUM(oi.price + oi.freight_value), 2) AS gmv_brl,
            ROUND(
                SUM(oi.price + oi.freight_value) / NULLIF(COUNT(DISTINCT o.order_id), 0),
                2
            ) AS aov_brl
        FROM orders o
        JOIN order_items oi ON o.order_id = oi.order_id
        WHERE o.order_status NOT IN ('canceled', 'unavailable')
          AND o.order_purchase_timestamp >= %s::timestamp
          AND o.order_purchase_timestamp < %s::timestamp
        GROUP BY 1
        ORDER BY 1
    """
    rows = _run_param_query(settings, sql, (start_ts, end_exclusive_ts))
    return {"start_month": start, "end_month": end, "months": rows}


@mcp.tool()
def get_delivery_performance_by_state(min_orders: int = 200) -> dict[str, Any]:
    """Analyze delivery timeliness, seller lag, carrier transit days, and reviews by state."""
    bounded_min = max(1, int(min_orders))
    settings = get_settings()

    sql = """
        SELECT
            c.customer_state,
            COUNT(*) AS delivered_orders,
            ROUND(
                100.0 * AVG(
                    CASE
                        WHEN o.order_estimated_delivery_date IS NULL THEN NULL
                        WHEN o.order_delivered_customer_date > o.order_estimated_delivery_date
                        THEN 1 ELSE 0
                    END
                ),
                2
            ) AS late_pct,
            ROUND(
                AVG(
                    EXTRACT(EPOCH FROM (o.order_delivered_carrier_date - o.order_approved_at))
                    / 86400.0
                )::numeric,
                2
            ) AS avg_seller_handoff_days,
            ROUND(
                AVG(
                    EXTRACT(
                        EPOCH FROM (
                            o.order_delivered_customer_date - o.order_delivered_carrier_date
                        )
                    ) / 86400.0
                )::numeric,
                2
            ) AS avg_carrier_transit_days,
            ROUND(AVG(r.review_score), 2) AS avg_review_score
        FROM orders o
        JOIN customers c ON o.customer_id = c.customer_id
        LEFT JOIN (
            SELECT order_id, AVG(review_score) AS review_score
            FROM order_reviews
            GROUP BY order_id
        ) r ON o.order_id = r.order_id
        WHERE o.order_status = 'delivered'
          AND o.order_delivered_customer_date IS NOT NULL
        GROUP BY c.customer_state
        HAVING COUNT(*) >= %s
        ORDER BY late_pct DESC
    """
    rows = _run_param_query(settings, sql, (bounded_min,), timeout_ms=20000)
    return {"min_orders": bounded_min, "states": rows}


@mcp.tool()
def get_category_revenue_drivers(
    baseline_month: str = "2018-07",
    target_month: str = "2018-08",
    limit: int = 10,
) -> dict[str, Any]:
    """Compare two months by English product category to identify top revenue drivers."""
    base_m = _validate_month(baseline_month)
    targ_m = _validate_month(target_month)
    base_start, base_end = _month_start_and_next(base_m)
    targ_start, targ_end = _month_start_and_next(targ_m)
    bounded_limit = max(1, min(int(limit), 50))
    settings = get_settings()

    sql = """
        WITH monthly_cat AS (
            SELECT
                COALESCE(
                    pct.product_category_name_english,
                    p.product_category_name,
                    'uncategorized'
                ) AS category,
                TO_CHAR(DATE_TRUNC('month', o.order_purchase_timestamp), 'YYYY-MM') AS month,
                COUNT(DISTINCT o.order_id) AS orders,
                ROUND(SUM(oi.price + oi.freight_value), 2) AS gmv_brl
            FROM orders o
            JOIN order_items oi ON o.order_id = oi.order_id
            JOIN products p ON oi.product_id = p.product_id
            LEFT JOIN product_category_translation pct
                ON p.product_category_name = pct.product_category_name
            WHERE o.order_status NOT IN ('canceled', 'unavailable')
              AND (
                  (o.order_purchase_timestamp >= %s::timestamp
                   AND o.order_purchase_timestamp < %s::timestamp)
                  OR
                  (o.order_purchase_timestamp >= %s::timestamp
                   AND o.order_purchase_timestamp < %s::timestamp)
              )
            GROUP BY 1, 2
        ),
        pivoted AS (
            SELECT
                category,
                COALESCE(MAX(CASE WHEN month = %s THEN orders END), 0) AS baseline_orders,
                COALESCE(MAX(CASE WHEN month = %s THEN gmv_brl END), 0) AS baseline_gmv_brl,
                COALESCE(MAX(CASE WHEN month = %s THEN orders END), 0) AS target_orders,
                COALESCE(MAX(CASE WHEN month = %s THEN gmv_brl END), 0) AS target_gmv_brl
            FROM monthly_cat
            GROUP BY category
        )
        SELECT
            category,
            baseline_orders,
            baseline_gmv_brl,
            target_orders,
            target_gmv_brl,
            ROUND((target_gmv_brl - baseline_gmv_brl)::numeric, 2) AS delta_gmv_brl
        FROM pivoted
        ORDER BY ABS(target_gmv_brl - baseline_gmv_brl) DESC
        LIMIT %s
    """
    rows = _run_param_query(
        settings,
        sql,
        (
            base_start,
            base_end,
            targ_start,
            targ_end,
            base_m,
            base_m,
            targ_m,
            targ_m,
            bounded_limit,
        ),
    )
    return {
        "baseline_month": base_m,
        "target_month": targ_m,
        "drivers": rows,
    }


@mcp.tool()
def run_readonly_sql(sql: str, max_rows: int = 100, timeout_ms: int = 5000) -> dict[str, Any]:
    """Execute a read-only PostgreSQL SELECT/WITH query validated by sqlglot AST guard."""
    settings = get_settings()
    bounded_rows = max(1, min(int(max_rows), 200))
    result = execute_readonly_sql(settings, sql, max_rows=bounded_rows, timeout_ms=timeout_ms)
    return cast(dict[str, Any], _json_safe(result))


@mcp.tool()
def search_enterprise_knowledge(
    query: str,
    top_k: int = 5,
    source_type: str | None = None,
    customer_state: str | None = None,
    max_review_score: int | None = None,
) -> dict[str, Any]:
    """Search SOP policies and real Olist reviews via Hybrid RAG (pgvector + FTS RRF)."""
    # Lazy-import ONNX/fastembed only for RAG queries so SQL tools stay fast over stdio
    from nexusiq.rag.embeddings import get_embedding_provider
    from nexusiq.rag.retriever import hybrid_search

    settings = get_settings()
    embedder = get_embedding_provider()
    hits = hybrid_search(
        settings,
        embedder,
        query,
        top_k=top_k,
        source_type=source_type,
        customer_state=customer_state,
        max_review_score=max_review_score,
    )
    return {"query": query, "count": len(hits), "hits": _json_safe(hits)}


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the olist-intel MCP server.")
    parser.add_argument(
        "--transport",
        choices=["stdio", "streamable-http"],
        default="stdio",
    )
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8001)
    args = parser.parse_args()

    if args.transport == "streamable-http":
        mcp.run(transport="streamable-http", host=args.host, port=args.port)
    else:
        mcp.run(transport="stdio")


if __name__ == "__main__":
    main()

