"""Application configuration loaded strictly from environment variables."""

from datetime import date
from functools import lru_cache
from pathlib import Path
from typing import Literal
from urllib.parse import quote

from pydantic import Field, computed_field
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_DEV_PASSWORDS = {"nexusiq_dev_password", "nexusiq_ro_dev_password", ""}


class Settings(BaseSettings):
    """Typed runtime settings validated at application startup."""

    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: Literal["development", "staging", "production", "test"] = "development"
    app_name: str = "SentraOps"
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    log_level: str = "INFO"

    # Historical reference date for the Olist real-world dataset (2016-2018)
    olist_as_of_date: date = date(2018, 8, 31)

    # PostgreSQL connection settings
    postgres_host: str = "localhost"
    postgres_port: int = 5432
    postgres_db: str = "nexusiq"
    postgres_user: str = "nexusiq_admin"
    postgres_password: str = "nexusiq_dev_password"
    postgres_readonly_user: str = "nexusiq_readonly"
    postgres_readonly_password: str = "nexusiq_ro_dev_password"
    postgres_pool_min_size: int = Field(default=1, ge=1)
    postgres_pool_max_size: int = Field(default=10, ge=1)

    # Provider-agnostic LLM configuration with bounded timeouts & retries
    llm_provider: Literal["google", "openai", "anthropic"] = "google"
    llm_fast_model: str = "gemini-3.5-flash-lite"
    llm_reasoning_model: str = "gemini-3.5-flash"
    gemini_api_key: str = ""
    llm_timeout_seconds: float = Field(default=45.0, ge=5.0, le=300.0)
    llm_max_retries: int = Field(default=2, ge=0, le=5)

    # MCP Integration settings
    mcp_transport: Literal["stdio", "streamable-http"] = "stdio"
    mcp_olist_intel_url: str = "http://127.0.0.1:8001/mcp"
    mcp_olist_ops_url: str = "http://127.0.0.1:8002/mcp"

    # Security, RBAC, and Rate Limiting
    api_auth_token: str = ""
    ops_approver_token: str = ""
    ops_execution_enabled: bool = True
    demo_readonly: bool = False
    rate_limit_enabled: bool = True
    rate_limit_default_per_min: int = Field(default=120, ge=1)
    rate_limit_investigations_per_min: int = Field(default=15, ge=1)

    # Performance & Caching
    metrics_cache_ttl_seconds: int = Field(default=300, ge=0, le=3600)

    @computed_field  # type: ignore[prop-decorator]
    @property
    def database_dsn(self) -> str:
        """Primary read-write DSN used for migrations, checkpoints, and writes."""
        return (
            f"postgresql://{quote(self.postgres_user, safe='')}:"
            f"{quote(self.postgres_password, safe='')}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )

    @computed_field  # type: ignore[prop-decorator]
    @property
    def readonly_database_dsn(self) -> str:
        """Least-privilege read-only DSN used by analytical SQL & MCP tools."""
        return (
            f"postgresql://{quote(self.postgres_readonly_user, safe='')}:"
            f"{quote(self.postgres_readonly_password, safe='')}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )

    def validate_deployment_security(self) -> list[str]:
        """Return security warnings/errors for non-local environments."""
        issues: list[str] = []
        if self.app_env in {"staging", "production"}:
            if not self.api_auth_token.strip():
                issues.append("API_AUTH_TOKEN must be set in staging/production.")
            if not self.ops_approver_token.strip():
                issues.append("OPS_APPROVER_TOKEN must be set in staging/production.")
            if self.postgres_password in DEFAULT_DEV_PASSWORDS:
                issues.append("Default POSTGRES_PASSWORD must not be used in staging/production.")
            if self.postgres_readonly_password in DEFAULT_DEV_PASSWORDS:
                issues.append(
                    "Default POSTGRES_READONLY_PASSWORD must not be used in staging/production."
                )
            if "*" in self.cors_origins:
                issues.append("Wildcard CORS_ORIGINS ('*') is disallowed in staging/production.")
        if self.demo_readonly and self.ops_execution_enabled:
            issues.append("DEMO_READONLY requires OPS_EXECUTION_ENABLED=false.")
        return issues


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings."""
    return Settings()
