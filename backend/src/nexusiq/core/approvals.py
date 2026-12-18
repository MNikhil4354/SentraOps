"""Parameter-bound human approval verification, RBAC, and append-only audit logging."""

from __future__ import annotations

import hashlib
import json
from typing import Any, Literal
from uuid import uuid4

import psycopg
from psycopg.rows import dict_row

from nexusiq.config import Settings

UserRole = Literal["ops_manager", "analyst", "viewer"]
APPROVER_ROLES: set[str] = {"ops_manager", "admin"}


class AuthorizationError(PermissionError):
    """Raised when an actor lacks RBAC permission for a requested operation."""


class ApprovalIntegrityError(ValueError):
    """Raised when approval parameters do not match the canonical SHA-256 hash."""


def compute_action_hash(action_type: str, target_entity: str, parameters: dict[str, Any]) -> str:
    """Compute canonical SHA-256 hash binding approval strictly to exact action + params."""
    canonical = json.dumps(
        {
            "action_type": action_type,
            "target_entity": target_entity,
            "parameters": parameters,
        },
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def verify_approver_role(role: str) -> None:
    """Independently verify backend RBAC before approving or executing mutations."""
    if role.lower() not in APPROVER_ROLES:
        raise AuthorizationError(
            f"Role '{role}' is not authorized to approve operational actions. "
            "Requires 'ops_manager' or 'admin'."
        )


def append_audit_log(
    conn: psycopg.Connection[Any],
    *,
    actor: str,
    actor_role: str,
    action: str,
    resource_type: str,
    resource_id: str,
    parameter_hash: str | None = None,
    details: dict[str, Any] | None = None,
) -> None:
    """Insert an immutable audit event into audit_logs."""
    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO audit_logs (
                actor, actor_role, action, resource_type,
                resource_id, parameter_hash, details
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s::jsonb)
            """,
            (
                actor,
                actor_role,
                action,
                resource_type,
                resource_id,
                parameter_hash,
                json.dumps(details or {}),
            ),
        )


def create_approval_request(
    settings: Settings,
    *,
    investigation_id: str | None,
    thread_id: str | None,
    action_type: str,
    target_entity: str,
    parameters: dict[str, Any],
    requested_by: str = "nexusiq_agent",
) -> dict[str, Any]:
    """Create a pending parameter-bound approval request and record audit event."""
    approval_id = f"apr_{uuid4().hex[:12]}"
    param_hash = compute_action_hash(action_type, target_entity, parameters)
    idempotency_key = f"idem_{approval_id}_{param_hash[:12]}"

    with psycopg.connect(settings.database_dsn, row_factory=dict_row) as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO approval_requests (
                    approval_id, investigation_id, thread_id, action_type,
                    target_entity, parameters, parameter_hash, idempotency_key,
                    status, requested_by
                )
                VALUES (%s, %s, %s, %s, %s, %s::jsonb, %s, %s, 'pending', %s)
                RETURNING *
                """,
                (
                    approval_id,
                    investigation_id,
                    thread_id,
                    action_type,
                    target_entity,
                    json.dumps(parameters),
                    param_hash,
                    idempotency_key,
                    requested_by,
                ),
            )
            row = cur.fetchone()
        append_audit_log(
            conn,
            actor=requested_by,
            actor_role="agent",
            action="propose_action",
            resource_type="approval_request",
            resource_id=approval_id,
            parameter_hash=param_hash,
            details={"action_type": action_type, "target_entity": target_entity},
        )
        conn.commit()

    return dict(row) if row else {}
