"""Unit tests for the AST-based read-only SQL security guard."""

import pytest

from nexusiq.core.sql_guard import UnsafeSQLError, validate_and_bound_sql


def test_allows_select_and_injects_limit() -> None:
    """Plain SELECT gets bounded with default max_rows LIMIT."""
    safe = validate_and_bound_sql("SELECT order_status, COUNT(*) FROM orders GROUP BY 1")
    assert "LIMIT 200" in safe


def test_clamps_excessive_limit() -> None:
    """Excessive LIMIT values are clamped down to max_rows."""
    safe = validate_and_bound_sql("SELECT order_id FROM orders LIMIT 999999", max_rows=50)
    assert "LIMIT 50" in safe
    assert "999999" not in safe


def test_allows_cte_with_select() -> None:
    """WITH ... SELECT analytical CTE queries are permitted."""
    sql = """
    WITH monthly AS (
        SELECT DATE_TRUNC('month', order_purchase_timestamp) AS month, COUNT(*) AS orders
        FROM orders
        GROUP BY 1
    )
    SELECT * FROM monthly ORDER BY month
    """
    safe = validate_and_bound_sql(sql)
    assert safe.startswith("WITH monthly AS")
    assert "LIMIT 200" in safe


@pytest.mark.parametrize(
    "malicious_sql",
    [
        "",
        "DROP TABLE orders",
        "DELETE FROM orders WHERE order_id = '123'",
        "UPDATE customers SET customer_state = 'XX'",
        "INSERT INTO sellers VALUES ('a', '1', 'c', 's')",
        "SELECT * FROM orders; DROP TABLE orders;",
        "SELECT * FROM pg_catalog.pg_roles",
        "SELECT * FROM information_schema.tables",
        "SELECT * FROM pg_shadow",
        "COPY orders TO STDOUT",
    ],
)
def test_rejects_unsafe_or_system_queries(malicious_sql: str) -> None:
    """Mutations, multi-statements, and system catalogs must be rejected."""
    with pytest.raises(UnsafeSQLError):
        validate_and_bound_sql(malicious_sql)
