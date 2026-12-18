"""Autonomous Operations API: Parameter-Bound Human Approvals, RBAC, and Audit History."""

from __future__ import annotations

import json
from typing import Any, Literal

import anyio
import psycopg
from fastapi import APIRouter, Header, HTTPException, Request, status
from psycopg.rows import dict_row
from pydantic import BaseModel, Field

from nexusiq.config import Settings
from nexusiq.core.approvals import (
    ApprovalIntegrityError,
    AuthorizationError,
    append_audit_log,
    compute_action_hash,
    create_approval_request,
    verify_approver_role,
)
from nexusiq.core.security import (
    enforce_rate_limit,
    resolve_effective_role,
    sanitize_actor_id,
    validate_resource_id,
    verify_api_auth,
)
from nexusiq.core.telemetry import trace_span
from nexusiq.mcp_clients.manager import OPS_SERVER_SCRIPT, OlistMCPClientManager

router = APIRouter(prefix="/ops", tags=["operations"])


class ProposeActionRequest(BaseModel):
    """Payload to propose a consequential action requiring human approval."""

    investigation_id: str | None = Field(default=None, max_length=64)
    thread_id: str | None = Field(default=None, max_length=64)
    action_type: str = Field(min_length=2, max_length=64)
    target_entity: str = Field(min_length=1, max_length=128)
    parameters: dict[str, Any] = Field(default_factory=dict)


class DecideApprovalRequest(BaseModel):
    """Human decision payload bound to a specific approval_id."""

    decision: Literal["approve", "reject"]
    note: str = Field(default="", max_length=500)


def _list_approvals_sync(settings: Settings, limit: int = 50) -> list[dict[str, Any]]:
    with psycopg.connect(settings.database_dsn, row_factory=dict_row) as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT * FROM approval_requests
                ORDER BY created_at DESC
                LIMIT %s
                """,
                (limit,),
            )
            return [dict(r) for r in cur.fetchall()]


def _list_audit_logs_sync(settings: Settings, limit: int = 50) -> list[dict[str, Any]]:
    with psycopg.connect(settings.database_dsn, row_factory=dict_row) as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT * FROM audit_logs
                ORDER BY audit_id DESC
                LIMIT %s
                """,
                (limit,),
            )
            return [dict(r) for r in cur.fetchall()]


@router.post("/approvals", status_code=status.HTTP_201_CREATED)
async def propose_approval(
    payload: ProposeActionRequest,
    request: Request,
    x_user_id: str = Header(default="nexusiq_analyst"),
) -> dict[str, Any]:
    """Stage a parameter-bound operational action for human approval."""
    settings: Settings = request.app.state.settings
    verify_api_auth(request, settings)
    if settings.demo_readonly:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Operational writes are disabled in the reviewer demo.",
        )
    enforce_rate_limit(
        request,
        settings,
        bucket="ops_write",
        limit=settings.rate_limit_default_per_min,
    )
    safe_actor = sanitize_actor_id(x_user_id, fallback="nexusiq_analyst")
    created = await anyio.to_thread.run_sync(
        lambda: create_approval_request(
            settings,
            investigation_id=payload.investigation_id,
            thread_id=payload.thread_id,
            action_type=payload.action_type.strip(),
            target_entity=payload.target_entity.strip(),
            parameters=payload.parameters,
            requested_by=safe_actor,
        )
    )
    return created


@router.get("/approvals")
async def list_approvals(request: Request, limit: int = 50) -> dict[str, Any]:
    """List approval requests and their execution status."""
    settings: Settings = request.app.state.settings
    verify_api_auth(request, settings)
    rows = await anyio.to_thread.run_sync(
        _list_approvals_sync,
        settings,
        max(1, min(limit, 100)),
    )
    return {"count": len(rows), "approvals": rows}


@router.post("/approvals/{approval_id}/decide")
async def decide_approval(
    approval_id: str,
    payload: DecideApprovalRequest,
    request: Request,
    x_user_role: str = Header(default="analyst"),
    x_user_id: str = Header(default="ops_lead"),
) -> dict[str, Any]:
    """Verify RBAC + SHA-256 parameter hash, then execute via olist-ops MCP if approved."""
    settings: Settings = request.app.state.settings
    verify_api_auth(request, settings)
    if settings.demo_readonly:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Operational writes are disabled in the reviewer demo.",
        )
    enforce_rate_limit(
        request,
        settings,
        bucket="ops_decide",
        limit=settings.rate_limit_default_per_min,
    )
    safe_approval_id = validate_resource_id(approval_id, label="approval_id")
    safe_actor = sanitize_actor_id(x_user_id, fallback="ops_lead")

    if not settings.ops_execution_enabled and payload.decision == "approve":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Operational execution is disabled in this environment.",
        )

    effective_role = resolve_effective_role(request, settings, x_user_role)
    try:
        verify_approver_role(effective_role)
    except AuthorizationError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=str(exc),
        ) from exc

    def _load_and_verify() -> dict[str, Any]:
        with psycopg.connect(settings.database_dsn, row_factory=dict_row) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT * FROM approval_requests WHERE approval_id = %s FOR UPDATE",
                    (safe_approval_id,),
                )
                row = cur.fetchone()
                if row is None:
                    raise KeyError(f"Approval {safe_approval_id!r} not found.")
                if row["status"] != "pending":
                    raise ValueError(
                        f"Approval {safe_approval_id!r} is already '{row['status']}'."
                    )

                expected_hash = compute_action_hash(
                    str(row["action_type"]),
                    str(row["target_entity"]),
                    dict(row["parameters"]),
                )
                if expected_hash != row["parameter_hash"]:
                    raise ApprovalIntegrityError(
                        "Parameter hash mismatch; execution aborted for security."
                    )

                if payload.decision == "reject":
                    cur.execute(
                        """
                        UPDATE approval_requests
                        SET status = 'rejected',
                            approved_by = %s,
                            decision_note = %s,
                            decided_at = now()
                        WHERE approval_id = %s
                        RETURNING *
                        """,
                        (safe_actor, payload.note, safe_approval_id),
                    )
                    updated = dict(cur.fetchone() or {})
                    append_audit_log(
                        conn,
                        actor=safe_actor,
                        actor_role=effective_role,
                        action="reject_action",
                        resource_type="approval_request",
                        resource_id=safe_approval_id,
                        parameter_hash=expected_hash,
                        details={"note": payload.note},
                    )
                    conn.commit()
                    return updated

                cur.execute(
                    """
                    UPDATE approval_requests
                    SET status = 'approved',
                        approved_by = %s,
                        decision_note = %s,
                        decided_at = now()
                    WHERE approval_id = %s
                    RETURNING *
                    """,
                    (safe_actor, payload.note, safe_approval_id),
                )
                approved = dict(cur.fetchone() or {})
                append_audit_log(
                    conn,
                    actor=safe_actor,
                    actor_role=effective_role,
                    action="approve_action",
                    resource_type="approval_request",
                    resource_id=safe_approval_id,
                    parameter_hash=expected_hash,
                    details={"note": payload.note},
                )
                conn.commit()
                return approved

    try:
        record = await anyio.to_thread.run_sync(_load_and_verify)
    except KeyError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ApprovalIntegrityError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    if payload.decision == "reject":
        return {"approval": record, "execution": None}

    # Execute approved action through the isolated olist-ops MCP server
    ops_manager = OlistMCPClientManager(settings, server_script=OPS_SERVER_SCRIPT)
    try:
        with trace_span("mcp.olist_ops.execute", approval_id=safe_approval_id):
            exec_result = await ops_manager.call_tool(
                "execute_approved_intervention",
                {
                    "approval_id": safe_approval_id,
                    "action_type": str(record["action_type"]),
                    "target_entity": str(record["target_entity"]),
                    "parameters_json": json.dumps(record["parameters"]),
                    "idempotency_key": str(record["idempotency_key"]),
                },
            )
    except Exception as exc:
        err_msg = str(exc)[:300]

        def _mark_failed() -> None:
            with psycopg.connect(settings.database_dsn) as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        UPDATE approval_requests
                        SET status = 'failed',
                            execution_result = %s::jsonb
                        WHERE approval_id = %s
                        """,
                        (json.dumps({"error": "MCP execution failed"}), safe_approval_id),
                    )
                append_audit_log(
                    conn,
                    actor="olist_ops_mcp",
                    actor_role="system",
                    action="execute_failed",
                    resource_type="approval_request",
                    resource_id=safe_approval_id,
                    parameter_hash=str(record["parameter_hash"]),
                    details={"error": err_msg},
                )
                conn.commit()

        await anyio.to_thread.run_sync(_mark_failed)
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Operational execution failed via olist-ops MCP.",
        ) from exc

    def _mark_executed() -> dict[str, Any]:
        with psycopg.connect(settings.database_dsn, row_factory=dict_row) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    UPDATE approval_requests
                    SET status = 'executed',
                        execution_result = %s::jsonb,
                        executed_at = now()
                    WHERE approval_id = %s
                    RETURNING *
                    """,
                    (json.dumps(exec_result), safe_approval_id),
                )
                updated = dict(cur.fetchone() or {})
            append_audit_log(
                conn,
                actor="olist_ops_mcp",
                actor_role="system",
                action="execute_action",
                resource_type="approval_request",
                resource_id=safe_approval_id,
                parameter_hash=str(record["parameter_hash"]),
                details=exec_result,
            )
            conn.commit()
            return updated

    final_record = await anyio.to_thread.run_sync(_mark_executed)
    return {"approval": final_record, "execution": exec_result}


@router.get("/audit-logs")
async def get_audit_logs(request: Request, limit: int = 50) -> dict[str, Any]:
    """Return latest immutable audit log events."""
    settings: Settings = request.app.state.settings
    verify_api_auth(request, settings)
    rows = await anyio.to_thread.run_sync(
        _list_audit_logs_sync, settings, max(1, min(limit, 100))
    )
    return {"count": len(rows), "audit_logs": rows}
