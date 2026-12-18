"""PostgreSQL async connection pool and readiness checks."""

from typing import Any

from psycopg_pool import AsyncConnectionPool

from nexusiq.config import Settings


async def create_db_pool(settings: Settings) -> AsyncConnectionPool[Any]:
    """Create and open an async PostgreSQL connection pool."""
    pool: AsyncConnectionPool[Any] = AsyncConnectionPool(
        conninfo=settings.database_dsn,
        min_size=settings.postgres_pool_min_size,
        max_size=settings.postgres_pool_max_size,
        open=False,
    )
    await pool.open(wait=True, timeout=5.0)
    return pool


async def check_database_health(pool: AsyncConnectionPool[Any]) -> dict[str, Any]:
    """Verify PostgreSQL connectivity and pgvector extension availability."""
    async with pool.connection() as conn:
        async with conn.cursor() as cur:
            await cur.execute(
                """
                SELECT
                    current_database(),
                    EXISTS(SELECT 1 FROM pg_extension WHERE extname = 'vector') AS pgvector_enabled
                """
            )
            row = await cur.fetchone()
    if row is None:
        return {"connected": False, "pgvector_enabled": False}
    return {
        "connected": True,
        "database": row[0],
        "pgvector_enabled": bool(row[1]),
    }
