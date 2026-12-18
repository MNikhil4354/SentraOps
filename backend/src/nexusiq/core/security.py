"""Security helpers: token authentication, server-verified RBAC, and rate limiting."""

from __future__ import annotations

import hmac
import re
import threading
import time
from collections import defaultdict, deque

from fastapi import HTTPException, Request, status

from nexusiq.config import Settings

ACTOR_ID_PATTERN = re.compile(r"^[a-zA-Z0-9_.-]{1,64}$")
RESOURCE_ID_PATTERN = re.compile(r"^[a-zA-Z0-9_-]{3,64}$")


def sanitize_actor_id(raw_actor: str, fallback: str = "anonymous") -> str:
    """Validate and bound an actor identifier from request headers."""
    cleaned = raw_actor.strip()
    if ACTOR_ID_PATTERN.match(cleaned):
        return cleaned
    return fallback


def validate_resource_id(resource_id: str, label: str = "resource_id") -> str:
    """Validate identifier format to reject malformed path/query parameters."""
    cleaned = resource_id.strip()
    if not RESOURCE_ID_PATTERN.match(cleaned):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid {label} format.",
        )
    return cleaned


def _extract_bearer_token(request: Request) -> str:
    auth_header = request.headers.get("Authorization", "").strip()
    if auth_header.lower().startswith("bearer "):
        return auth_header[7:].strip()
    return ""


def verify_api_auth(request: Request, settings: Settings) -> None:
    """Enforce Bearer token auth when configured or required by environment."""
    expected = settings.api_auth_token.strip()
    if settings.app_env in {"staging", "production"} and not expected:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Server authentication is not configured for this environment.",
        )
    if not expected:
        return

    provided = _extract_bearer_token(request)
    if not provided or not hmac.compare_digest(provided, expected):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing or invalid bearer authentication token.",
            headers={"WWW-Authenticate": "Bearer"},
        )


def resolve_effective_role(
    request: Request,
    settings: Settings,
    claimed_role: str,
) -> str:
    """Prevent client-controlled role escalation in protected/non-dev environments.

    - In staging/production, or whenever OPS_APPROVER_TOKEN is configured,
      client-supplied `X-User-Role` cannot grant approver privileges without a
      matching `X-Ops-Approver-Token` (or `Authorization: Bearer <ops_approver_token>`).
    - In local development/test without OPS_APPROVER_TOKEN, header-based role
      selection remains enabled for interactive RBAC boundary testing.
    """
    normalized = claimed_role.strip().lower()
    approver_secret = settings.ops_approver_token.strip()

    if settings.app_env in {"staging", "production"} or approver_secret:
        if not approver_secret:
            return "analyst"
        header_token = request.headers.get("X-Ops-Approver-Token", "").strip()
        bearer_token = _extract_bearer_token(request)
        token = header_token or bearer_token
        if token and hmac.compare_digest(token, approver_secret):
            return normalized if normalized in {"ops_manager", "admin"} else "ops_manager"
        return "analyst"

    return normalized or "analyst"


class SlidingWindowRateLimiter:
    """Thread-safe in-memory sliding-window rate limiter keyed by client + bucket."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._events: dict[str, deque[float]] = defaultdict(deque)

    def check(self, key: str, limit: int, window_seconds: int = 60) -> int | None:
        """Record request and return Retry-After seconds if limit exceeded, else None."""
        now = time.monotonic()
        cutoff = now - window_seconds
        with self._lock:
            bucket = self._events[key]
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()
            if len(bucket) >= limit:
                retry_after = max(1, int(window_seconds - (now - bucket[0])) + 1)
                return retry_after
            bucket.append(now)
            return None


def enforce_rate_limit(
    request: Request,
    settings: Settings,
    *,
    bucket: str,
    limit: int,
    window_seconds: int = 60,
) -> None:
    """Enforce per-client sliding-window rate limit when enabled."""
    if not settings.rate_limit_enabled:
        return

    limiter: SlidingWindowRateLimiter | None = getattr(
        request.app.state, "rate_limiter", None
    )
    if limiter is None:
        limiter = SlidingWindowRateLimiter()
        request.app.state.rate_limiter = limiter

    client_ip = request.client.host if request.client else "unknown"
    retry_after = limiter.check(f"{bucket}:{client_ip}", limit=limit, window_seconds=window_seconds)
    if retry_after is not None:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Rate limit exceeded for '{bucket}'. Retry in {retry_after}s.",
            headers={"Retry-After": str(retry_after)},
        )
