"""Unit tests for the FastAPI health endpoint and settings."""

from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient

from nexusiq.config import Settings
from nexusiq.main import create_app


def test_settings_builds_dsns() -> None:
    """Verify read-write and read-only PostgreSQL DSNs use configured roles."""
    settings = Settings(
        postgres_user="admin_u",
        postgres_password="pw1",
        postgres_readonly_user="ro_u",
        postgres_readonly_password="pw2",
        postgres_host="db.local",
        postgres_port=5433,
        postgres_db="nxiq",
    )
    assert settings.database_dsn == "postgresql://admin_u:pw1@db.local:5433/nxiq"
    assert settings.readonly_database_dsn == "postgresql://ro_u:pw2@db.local:5433/nxiq"


def test_root_returns_service_links() -> None:
    """Root endpoint returns service info and links to /health and /docs."""
    with patch("nexusiq.main.create_db_pool", new=AsyncMock(side_effect=RuntimeError("down"))):
        app = create_app()
        with TestClient(app) as client:
            response = client.get("/")

    assert response.status_code == 200
    assert response.json()["health"] == "/health"
    assert response.json()["docs"] == "/docs"


def test_health_degraded_when_db_unavailable() -> None:
    """Health endpoint returns 503 degraded if database pool cannot connect."""
    with patch("nexusiq.main.create_db_pool", new=AsyncMock(side_effect=RuntimeError("down"))):
        app = create_app()
        with TestClient(app) as client:
            response = client.get("/health")

    assert response.status_code == 503
    payload = response.json()
    assert payload["status"] == "degraded"
    assert payload["database"]["connected"] is False


def test_health_ok_when_db_and_pgvector_ready() -> None:
    """Health endpoint returns 200 OK when Postgres and pgvector are both active."""
    fake_pool = AsyncMock()
    with (
        patch("nexusiq.main.create_db_pool", new=AsyncMock(return_value=fake_pool)),
        patch(
            "nexusiq.main.check_database_health",
            new=AsyncMock(
                return_value={"connected": True, "database": "nexusiq", "pgvector_enabled": True}
            ),
        ),
    ):
        app = create_app()
        with TestClient(app) as client:
            response = client.get("/health")

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["database"]["pgvector_enabled"] is True
    assert payload["olist_as_of_date"] == "2018-08-31"
