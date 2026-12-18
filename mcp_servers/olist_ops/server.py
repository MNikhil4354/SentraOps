"""Isolated Write-Gated Operations MCP Server (`olist-ops`).

Only executes mutations carrying a verified approval_id and idempotency_key.
Supports stdio and streamable-http transports.
"""

from __future__ import annotations

import argparse
import json
from typing import Any
from uuid import uuid4

import psycopg
from mcp.server import MCPServer
from psycopg.rows import dict_row

from nexusiq.config import get_settings

mcp = MCPServer("olist-ops")


def _record_idempotent_action(
    *,
    approval_id: str,
    action_type: str,
    target_entity: str,
    payload: dict[str, Any],
    idempotency_key: str,
) -> dict[str, Any]:
    """Persist an approved operational action idempotently inside PostgreSQL."""
    settings = get_settings()
    if not settings.ops_execution_enabled or settings.demo_readonly:
        raise PermissionError("Operational execution is disabled.")
    action_id = f"act_{uuid4().hex[:12]}"

    with psycopg.connect(settings.database_dsn, row_factory=dict_row) as conn:
        with conn.cursor() as cur:
            # Defense-in-depth: verify approval exists and was authorized before executing
            cur.execute(
                """
                SELECT approval_id, status, idempotency_key
                FROM approval_requests
                WHERE approval_id = %s
                """,
                (approval_id,),
            )
            approval_row = cur.fetchone()
            if approval_row is None:
                raise ValueError(f"Approval {approval_id!r} does not exist.")
            if approval_row["status"] not in {"approved", "executed"}:
                raise PermissionError(
                    f"Approval {approval_id!r} is '{approval_row['status']}', not approved."
                )
            if str(approval_row["idempotency_key"]) != idempotency_key:
                raise ValueError("Idempotency key mismatch for approval request.")

            cur.execute(
                """
                SELECT action_id, action_type, target_entity, created_at
                FROM operational_actions
                WHERE idempotency_key = %s
                """,
                (idempotency_key,),
            )
            existing = cur.fetchone()
            if existing is not None:
                return {
                    "executed": True,
                    "idempotent_replay": True,
                    "action_id": existing["action_id"],
                    "action_type": existing["action_type"],
                    "target_entity": existing["target_entity"],
                }

            cur.execute(
                """
                INSERT INTO operational_actions (
                    action_id, approval_id, action_type, target_entity, payload, idempotency_key
                )
                VALUES (%s, %s, %s, %s, %s::jsonb, %s)
                """,
                (
                    action_id,
                    approval_id,
                    action_type,
                    target_entity,
                    json.dumps(payload),
                    idempotency_key,
                ),
            )
        conn.commit()

    return {
        "executed": True,
        "idempotent_replay": False,
        "action_id": action_id,
        "action_type": action_type,
        "target_entity": target_entity,
        "payload": payload,
    }


@mcp.tool()
def issue_seller_sla_notice(
    approval_id: str,
    target_entity: str,
    reason: str,
    policy_reference: str,
    idempotency_key: str,
) -> dict[str, Any]:
    """Issue a formal SLA warning notice to an underperforming seller/cohort."""
    return _record_idempotent_action(
        approval_id=approval_id,
        action_type="issue_seller_sla_notice",
        target_entity=target_entity,
        payload={"reason": reason, "policy_reference": policy_reference},
        idempotency_key=idempotency_key,
    )


@mcp.tool()
def escalate_carrier_corridor(
    approval_id: str,
    target_entity: str,
    late_pct: float,
    policy_reference: str,
    idempotency_key: str,
) -> dict[str, Any]:
    """Escalate a high-delay regional shipping corridor for SLA recalibration."""
    return _record_idempotent_action(
        approval_id=approval_id,
        action_type="escalate_carrier_corridor",
        target_entity=target_entity,
        payload={"late_pct": late_pct, "policy_reference": policy_reference},
        idempotency_key=idempotency_key,
    )


@mcp.tool()
def execute_approved_intervention(
    approval_id: str,
    action_type: str,
    target_entity: str,
    parameters_json: str,
    idempotency_key: str,
) -> dict[str, Any]:
    """Execute a generic human-approved operational intervention idempotently."""
    payload = json.loads(parameters_json) if parameters_json else {}
    return _record_idempotent_action(
        approval_id=approval_id,
        action_type=action_type,
        target_entity=target_entity,
        payload=payload,
        idempotency_key=idempotency_key,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the olist-ops MCP server.")
    parser.add_argument(
        "--transport",
        choices=["stdio", "streamable-http"],
        default="stdio",
    )
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8002)
    args = parser.parse_args()

    if args.transport == "streamable-http":
        mcp.run(transport="streamable-http", host=args.host, port=args.port)
    else:
        mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
