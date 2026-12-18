"""FastAPI application entrypoint and lifecycle management."""

from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from typing import Any

import structlog
from fastapi import FastAPI, Request, Response, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from nexusiq import __version__
from nexusiq.api.investigation_routes import router as investigation_router
from nexusiq.api.mcp_routes import router as mcp_router
from nexusiq.api.metrics_routes import router as metrics_router
from nexusiq.api.ml_routes import router as ml_router
from nexusiq.api.ops_routes import router as ops_router
from nexusiq.config import Settings, get_settings
from nexusiq.core.security import SlidingWindowRateLimiter
from nexusiq.core.telemetry import configure_telemetry
from nexusiq.db.pool import check_database_health, create_db_pool
from nexusiq.llm.gateway import LLMGateway
from nexusiq.mcp_clients.manager import OlistMCPClientManager

logger = structlog.get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Manage startup and shutdown of shared infrastructure pools."""
    settings: Settings = get_settings()
    security_issues = settings.validate_deployment_security()
    if security_issues:
        for issue in security_issues:
            logger.error("deployment_security_misconfiguration", issue=issue)
        if settings.app_env == "production":
            raise RuntimeError(
                "Refusing to start in production with security misconfigurations: "
                + "; ".join(security_issues)
            )

    pool = None
    try:
        pool = await create_db_pool(settings)
        logger.info("postgres_pool_opened", host=settings.postgres_host, db=settings.postgres_db)
    except Exception as exc:
        logger.warning("postgres_pool_unavailable_at_startup", error=str(exc))

    app.state.settings = settings
    app.state.db_pool = pool
    app.state.mcp_manager = OlistMCPClientManager(settings)
    app.state.llm_gateway = LLMGateway(settings)
    app.state.rate_limiter = SlidingWindowRateLimiter()
    try:
        yield
    finally:
        if pool is not None:
            await pool.close(timeout=2.0)
            logger.info("postgres_pool_closed")


def create_app() -> FastAPI:
    """Create and configure the FastAPI application instance."""
    settings = get_settings()
    configure_telemetry(settings.app_name.lower())
    app = FastAPI(
        title=settings.app_name,
        version=__version__,
        description=(
            "SentraOps — Enterprise Agentic Intelligence & Operations Platform. "
            "From Intelligence to Action."
        ),
        lifespan=lifespan,
    )

    allowed_origins = [
        origin.strip() for origin in settings.cors_origins.split(",") if origin.strip()
    ]
    app.add_middleware(
        CORSMiddleware,
        allow_origins=allowed_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["Content-Type", "Authorization", "X-User-Role", "X-User-Id"],
    )

    @app.middleware("http")
    async def add_security_headers(
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        if request.url.path.startswith(("/ops", "/investigations", "/mcp")):
            response.headers.setdefault("Cache-Control", "no-store")
        return response

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
        logger.error("unhandled_api_error", path=request.url.path, error=str(exc))
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={"detail": "Internal server error."},
        )

    app.include_router(mcp_router)
    app.include_router(investigation_router)
    app.include_router(metrics_router)
    app.include_router(ml_router)
    app.include_router(ops_router)

    @app.get("/", tags=["system"])
    async def root() -> dict[str, str]:
        """Root service discovery endpoint."""
        return {
            "service": settings.app_name,
            "version": __version__,
            "health": "/health",
            "docs": "/docs",
        }

    @app.get("/health", tags=["system"])
    async def health(request: Request) -> JSONResponse:
        """Liveness and database/pgvector readiness endpoint."""
        pool = getattr(request.app.state, "db_pool", None)
        if pool is None:
            return JSONResponse(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                content={
                    "status": "degraded",
                    "version": __version__,
                    "database": {"connected": False, "pgvector_enabled": False},
                },
            )

        try:
            db_status: dict[str, Any] = await check_database_health(pool)
        except Exception as exc:
            logger.warning("health_check_failed", error=str(exc))
            return JSONResponse(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                content={
                    "status": "degraded",
                    "version": __version__,
                    "database": {"connected": False, "pgvector_enabled": False},
                },
            )

        http_status = (
            status.HTTP_200_OK
            if db_status.get("connected") and db_status.get("pgvector_enabled")
            else status.HTTP_503_SERVICE_UNAVAILABLE
        )
        return JSONResponse(
            status_code=http_status,
            content={
                "status": "ok" if http_status == status.HTTP_200_OK else "degraded",
                "version": __version__,
                "olist_as_of_date": settings.olist_as_of_date.isoformat(),
                "database": db_status,
            },
        )

    return app


app = create_app()
