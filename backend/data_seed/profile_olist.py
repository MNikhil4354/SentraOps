"""Profile real Olist business trends and anomalies via the read-only SQL guard."""

from nexusiq.config import get_settings
from nexusiq.core.sql_guard import execute_readonly_sql


def run_profile() -> None:
    """Execute read-only analytical queries to inspect real Olist patterns."""
    settings = get_settings()

    queries = {
        "Monthly Orders & Revenue (2018)": """
            SELECT
                TO_CHAR(DATE_TRUNC('month', o.order_purchase_timestamp), 'YYYY-MM') AS month,
                COUNT(DISTINCT o.order_id) AS orders,
                ROUND(SUM(oi.price + oi.freight_value), 2) AS gmv_brl
            FROM orders o
            JOIN order_items oi ON o.order_id = oi.order_id
            WHERE o.order_status NOT IN ('canceled', 'unavailable')
              AND o.order_purchase_timestamp >= '2018-01-01'
              AND o.order_purchase_timestamp < '2018-09-01'
            GROUP BY 1
            ORDER BY 1
        """,
        "Top States by Late Delivery Rate (min 500 delivered orders)": """
            SELECT
                c.customer_state,
                COUNT(*) AS delivered_orders,
                ROUND(
                    100.0 * AVG(
                        CASE
                            WHEN o.order_delivered_customer_date > o.order_estimated_delivery_date
                            THEN 1 ELSE 0
                        END
                    ),
                    2
                ) AS late_pct,
                ROUND(AVG(r.review_score), 2) AS avg_review_score
            FROM orders o
            JOIN customers c ON o.customer_id = c.customer_id
            LEFT JOIN order_reviews r ON o.order_id = r.order_id
            WHERE o.order_status = 'delivered'
              AND o.order_delivered_customer_date IS NOT NULL
            GROUP BY c.customer_state
            HAVING COUNT(*) >= 500
            ORDER BY late_pct DESC
            LIMIT 10
        """,
        "Review Score Impact: On-Time vs Late Deliveries": """
            SELECT
                CASE
                    WHEN o.order_delivered_customer_date > o.order_estimated_delivery_date
                    THEN 'late'
                    ELSE 'on_time'
                END AS delivery_timeliness,
                COUNT(*) AS orders,
                ROUND(AVG(r.review_score), 2) AS avg_score,
                ROUND(
                    100.0 * AVG(CASE WHEN r.review_score <= 2 THEN 1 ELSE 0 END),
                    2,
                ) AS pct_low_score
            FROM orders o
            JOIN order_reviews r ON o.order_id = r.order_id
            WHERE o.order_status = 'delivered'
              AND o.order_delivered_customer_date IS NOT NULL
            GROUP BY 1
        """,
    }

    for title, sql in queries.items():
        print(f"\n=== {title} ===")
        result = execute_readonly_sql(settings, sql)
        for row in result["rows"]:
            print(" ", row)


if __name__ == "__main__":
    run_profile()
