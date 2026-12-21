"""FastAPI endpoints for running and inspecting AI business investigations."""

from __future__ import annotations

import json
from typing import Any
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Request, status
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from psycopg.rows import dict_row
from pydantic import BaseModel, Field

from nexusiq.agents.investigation_graph import InvestigationState, build_investigation_graph
from nexusiq.agents.question_limits import is_provider_unavailable
from nexusiq.config import Settings
from nexusiq.core.security import enforce_rate_limit, validate_resource_id, verify_api_auth
from nexusiq.llm.gateway import LLMConfigurationError, LLMGateway
from nexusiq.mcp_clients.manager import OlistMCPClientManager

router = APIRouter(prefix="/investigations", tags=["investigations"])

DEMO_QUESTIONS = frozenset({
    "Why did Olist revenue decrease this month?",
    "Which states breach our delivery SLA policies and have the lowest review scores?",
    "What caused low customer review scores in RJ and MA?",
})


class InvestigationRequest(BaseModel):
    """Input payload to launch a new SentraOps business investigation."""

    question: str = Field(min_length=5, max_length=1000)
    tenant_id: str = Field(
        default="olist_default",
        min_length=1,
        max_length=64,
        pattern=r"^[a-zA-Z0-9_-]+$",
    )


async def _persist_investigation(
    pool: Any,
    investigation_id: str,
    thread_id: str,
    state: dict[str, Any],
) -> None:
    plan = state.get("plan", {})
    question_type = str(plan.get("question_type", "general"))
    async with pool.connection() as conn:
        async with conn.cursor() as cur:
            await cur.execute(
                """
                INSERT INTO investigations (
                    investigation_id, thread_id, tenant_id, question,
                    question_type, status, plan, analytics_summary, report, trace_steps
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s::jsonb, %s::jsonb, %s::jsonb, %s::jsonb)
                """,
                (
                    investigation_id,
                    thread_id,
                    state["tenant_id"],
                    state["question"],
                    question_type,
                    "completed",
                    json.dumps(plan),
                    json.dumps(state.get("analytics_summary", {})),
                    json.dumps(state.get("report", {})),
                    json.dumps(state.get("trace_steps", [])),
                ),
            )
        await conn.commit()


@router.post("", status_code=status.HTTP_201_CREATED)
async def run_investigation(
    payload: InvestigationRequest,
    request: Request,
) -> dict[str, Any]:
    """Run an end-to-end LangGraph investigation and persist checkpoints + report."""
    settings: Settings = request.app.state.settings
    verify_api_auth(request, settings)
    enforce_rate_limit(
        request,
        settings,
        bucket="investigations",
        limit=settings.rate_limit_investigations_per_min,
    )

    if settings.demo_readonly and payload.tenant_id != "olist_default":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="The public demo only supports the default tenant.",
        )

    pool = getattr(request.app.state, "db_pool", None)
    mcp_manager: OlistMCPClientManager = request.app.state.mcp_manager
    llm_gateway: LLMGateway = getattr(
        request.app.state,
        "llm_gateway",
        LLMGateway(settings),
    )

    if pool is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database pool is unavailable.",
        )

    cleaned_question = payload.question.strip()
    if len(cleaned_question) < 5:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Question must contain at least 5 non-whitespace characters.",
        )

    is_custom_demo = settings.demo_readonly and cleaned_question not in DEMO_QUESTIONS

    if settings.demo_readonly and not is_custom_demo:
        # Fixed questions over a historical snapshot can reuse completed results.
        # This also bounds stored demo history; one Cloud Run instance with
        # concurrency 1 serializes initial requests.
        async with pool.connection() as conn:
            async with conn.cursor(row_factory=dict_row) as cur:
                await cur.execute(
                    """
                    SELECT investigation_id, thread_id, question, plan,
                           analytics_summary, report, trace_steps
                    FROM investigations
                    WHERE question = %s AND tenant_id = 'olist_default'
                      AND status = 'completed'
                    ORDER BY created_at DESC LIMIT 1
                    """,
                    (cleaned_question,),
                )
                existing = await cur.fetchone()
        if existing is not None:
            return dict(existing)

    investigation_id = f"inv_{uuid4().hex[:12]}"
    thread_id = f"thread_{uuid4().hex[:12]}"

    initial_state: InvestigationState = {
        "question": cleaned_question,
        "tenant_id": payload.tenant_id.strip(),
        "as_of_date": settings.olist_as_of_date.isoformat(),
        "plan": {},
        "sql_evidence": {},
        "rag_evidence": [],
        "analytics_summary": {},
        "follow_up_evidence": [],
        "report": {},
        "iterations": 0,
        "trace_steps": [],
    }

    try:
        if is_custom_demo:
            # Do not persist anonymous custom questions or graph checkpoints.
            graph = build_investigation_graph(
                settings=settings,
                llm_gateway=llm_gateway,
                mcp_manager=mcp_manager,
                checkpointer=None,
            )
            final_state = await graph.ainvoke(initial_state)
        else:
            async with AsyncPostgresSaver.from_conn_string(settings.database_dsn) as checkpointer:
                await checkpointer.setup()
                graph = build_investigation_graph(
                    settings=settings,
                    llm_gateway=llm_gateway,
                    mcp_manager=mcp_manager,
                    checkpointer=checkpointer,
                )
                final_state = await graph.ainvoke(
                    initial_state,
                    config={"configurable": {"thread_id": thread_id}},
                )
    except LLMConfigurationError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc
    except TimeoutError as exc:
        raise HTTPException(
            status_code=status.HTTP_504_GATEWAY_TIMEOUT,
            detail="Investigation LLM request timed out.",
        ) from exc
    except Exception as exc:
        if is_provider_unavailable(exc):
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="The AI service is temporarily unavailable or busy. Please wait a minute and try again.",
            ) from exc
        raise

    if not is_custom_demo:
        await _persist_investigation(pool, investigation_id, thread_id, final_state)

    return {
        "investigation_id": investigation_id,
        "thread_id": thread_id,
        "question": final_state["question"],
        "plan": final_state["plan"],
        "analytics_summary": final_state["analytics_summary"],
        "report": final_state["report"],
        "trace_steps": final_state["trace_steps"],
    }


@router.get("")
async def list_investigations(request: Request, limit: int = 20) -> dict[str, Any]:
    """List recent persisted investigations."""
    settings: Settings = request.app.state.settings
    verify_api_auth(request, settings)
    pool = getattr(request.app.state, "db_pool", None)
    if pool is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database pool is unavailable.",
        )
    bounded = max(1, min(limit, 100))
    async with pool.connection() as conn:
        async with conn.cursor(row_factory=dict_row) as cur:
            await cur.execute(
                """
                SELECT investigation_id, thread_id, tenant_id, question,
                       question_type, status, created_at
                FROM investigations
                ORDER BY created_at DESC
                LIMIT %s
                """,
                (bounded,),
            )
            rows = await cur.fetchall()
    return {"count": len(rows), "investigations": rows}


@router.get("/{investigation_id}")
async def get_investigation(investigation_id: str, request: Request) -> dict[str, Any]:
    """Fetch a full persisted investigation report by ID."""
    settings: Settings = request.app.state.settings
    verify_api_auth(request, settings)
    safe_id = validate_resource_id(investigation_id, label="investigation_id")
    pool = getattr(request.app.state, "db_pool", None)
    if pool is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database pool is unavailable.",
        )
    async with pool.connection() as conn:
        async with conn.cursor(row_factory=dict_row) as cur:
            await cur.execute(
                "SELECT * FROM investigations WHERE investigation_id = %s",
                (safe_id,),
            )
            row = await cur.fetchone()
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Investigation {safe_id!r} not found.",
        )
    return dict(row)

