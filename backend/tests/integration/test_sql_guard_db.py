"""Integration tests verifying read-only SQL execution against live PostgreSQL."""

import psycopg
import pytest

from nexusiq.config import get_settings
from nexusiq.core.sql_guard import UnsafeSQLError, execute_readonly_sql


def test_readonly_sql_queries_live_olist_orders() -> None:
    """Verify AST-validated SQL executes cleanly via nexusiq_readonly."""
    settings = get_settings()
    result = execute_readonly_sql(
        settings,
        "SELECT COUNT(*) AS total_orders FROM orders",
    )
    assert result["row_count"] == 1
    assert result["rows"][0]["total_orders"] > 90000


def test_readonly_sql_blocks_mutation_before_db() -> None:
    """AST guard blocks destructive SQL before hitting PostgreSQL."""
    settings = get_settings()
    with pytest.raises(UnsafeSQLError):
        execute_readonly_sql(settings, "DELETE FROM orders")


def test_postgres_role_itself_blocks_write_even_without_ast_guard() -> None:
    """Defense-in-depth: nexusiq_readonly role rejects INSERT at the DB kernel level."""
    settings = get_settings()
    with psycopg.connect(settings.readonly_database_dsn) as conn:
        with conn.cursor() as cur:
            with pytest.raises(psycopg.errors.InsufficientPrivilege):
                cur.execute(
                    "INSERT INTO product_category_translation VALUES ('test_pt', 'test_en')"
                )
