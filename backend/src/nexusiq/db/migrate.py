"""Versioned SQL migration runner for PostgreSQL."""

from pathlib import Path

import psycopg
import structlog

from nexusiq.config import Settings, get_settings

logger = structlog.get_logger(__name__)
MIGRATIONS_DIR = Path(__file__).resolve().parent / "migrations"


def apply_migrations(settings: Settings | None = None) -> list[str]:
    """Apply pending *.sql migrations in filename order and return applied versions."""
    cfg = settings or get_settings()
    migration_files = sorted(MIGRATIONS_DIR.glob("*.sql"))
    applied: list[str] = []

    with psycopg.connect(cfg.database_dsn) as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS schema_migrations (
                    version TEXT PRIMARY KEY,
                    applied_at TIMESTAMPTZ NOT NULL DEFAULT now()
                )
                """
            )
            cur.execute("SELECT version FROM schema_migrations")
            existing = {row[0] for row in cur.fetchall()}

            for path in migration_files:
                version = path.name
                if version in existing:
                    continue
                sql_text = path.read_text(encoding="utf-8")
                cur.execute(sql_text)
                cur.execute(
                    "INSERT INTO schema_migrations (version) VALUES (%s)",
                    (version,),
                )
                applied.append(version)
                logger.info("migration_applied", version=version)

        conn.commit()
    return applied


if __name__ == "__main__":
    newly_applied = apply_migrations()
    print(f"Applied migrations: {newly_applied or 'none (up to date)'}")
