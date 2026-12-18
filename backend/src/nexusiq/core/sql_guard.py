"""AST-based read-only SQL validator and bounded analytical query executor."""

from typing import Any

import psycopg
import sqlglot
from psycopg.rows import dict_row
from sqlglot import exp
from sqlglot.errors import ParseError

from nexusiq.config import Settings

BLOCKED_SCHEMAS = {"pg_catalog", "information_schema"}
BLOCKED_TABLE_PREFIXES = ("pg_",)
BLOCKED_FUNCTIONS = {
    "current_setting",
    "set_config",
    "dblink",
    "dblink_exec",
    "dblink_connect",
    "lo_import",
    "lo_export",
    "lo_get",
    "lo_put",
    "query_to_xml",
    "inet_server_addr",
    "inet_client_addr",
    "version",
    "current_version",
}
FORBIDDEN_EXPRESSIONS: tuple[type[exp.Expression], ...] = (
    exp.Insert,
    exp.Update,
    exp.Delete,
    exp.Drop,
    exp.Alter,
    exp.Create,
    exp.Command,
    exp.Copy,
    exp.Set,
    exp.Transaction,
    exp.Commit,
    exp.Rollback,
    exp.Grant,
    exp.Merge,
    exp.Into,
    exp.CurrentVersion,
)


class UnsafeSQLError(ValueError):
    """Raised when a SQL query violates SentraOps's read-only analytical policy."""


def validate_and_bound_sql(sql: str, max_rows: int = 200) -> str:
    """Parse PostgreSQL SQL via AST, reject unsafe operations, and enforce a row limit."""
    stripped = sql.strip()
    if not stripped:
        raise UnsafeSQLError("SQL query cannot be empty.")

    try:
        parsed = sqlglot.parse(stripped, read="postgres")
    except ParseError as exc:
        raise UnsafeSQLError(f"Invalid SQL syntax: {exc}") from exc

    statements = [stmt for stmt in parsed if stmt is not None]
    if len(statements) != 1:
        raise UnsafeSQLError("Exactly one SQL statement is allowed per query.")

    root = statements[0]
    if not isinstance(root, (exp.Select, exp.Union)):
        raise UnsafeSQLError(
            f"Only SELECT/WITH/UNION read queries are permitted, got {type(root).__name__}."
        )

    for node in root.walk():
        if isinstance(node, FORBIDDEN_EXPRESSIONS):
            raise UnsafeSQLError(f"Forbidden SQL operation detected: {type(node).__name__}.")

        if isinstance(node, exp.Table):
            schema_name = (node.db or "").lower()
            table_name = (node.name or "").lower()
            if schema_name in BLOCKED_SCHEMAS:
                raise UnsafeSQLError(f"Access to system schema '{schema_name}' is forbidden.")
            if table_name.startswith(BLOCKED_TABLE_PREFIXES):
                raise UnsafeSQLError(f"Access to system table '{table_name}' is forbidden.")

        if isinstance(node, exp.Func):
            if isinstance(node, exp.Anonymous):
                func_name = str(node.name or "").lower()
            else:
                func_name = node.sql_name().lower() if hasattr(node, "sql_name") else ""
            if func_name.startswith("pg_") or func_name in BLOCKED_FUNCTIONS:
                raise UnsafeSQLError(f"Function '{func_name}' is forbidden in analytical SQL.")

    # Enforce or clamp LIMIT on the outer query
    existing_limit = root.args.get("limit")
    if isinstance(existing_limit, exp.Limit) and isinstance(
        existing_limit.expression, exp.Literal
    ):
        try:
            requested = int(existing_limit.expression.this)
            bounded = max(1, min(requested, max_rows))
        except ValueError:
            bounded = max_rows
        root.set("limit", exp.Limit(expression=exp.Literal.number(bounded)))
    else:
        root.set("limit", exp.Limit(expression=exp.Literal.number(max_rows)))

    return root.sql(dialect="postgres")


def execute_readonly_sql(
    settings: Settings,
    sql: str,
    max_rows: int = 200,
    timeout_ms: int = 5000,
) -> dict[str, Any]:
    """Validate SQL via AST and execute it using the least-privilege readonly Postgres role."""
    safe_sql = validate_and_bound_sql(sql, max_rows=max_rows)
    bounded_timeout = max(100, min(int(timeout_ms), 30000))

    with psycopg.connect(settings.readonly_database_dsn, row_factory=dict_row) as conn:
        with conn.cursor() as cur:
            cur.execute("SET TRANSACTION READ ONLY")
            cur.execute(f"SET LOCAL statement_timeout = {bounded_timeout}")
            cur.execute(safe_sql)
            rows = cur.fetchall()

    return {
        "executed_sql": safe_sql,
        "row_count": len(rows),
        "rows": rows,
    }
