# ADR-001: Agent Orchestration Framework

**Status:** Accepted  
**Date:** 2026-12-12

## Context
SentraOps's Investigation Engine must understand natural-language business questions, plan multi-step investigations, run parallel SQL and document retrieval, execute deterministic statistical/ML checks, loop when evidence is weak, pause for human approval on consequential write actions, and recover cleanly from failures.

## Requirements
- Explicit, inspectable state transitions with cyclic conditional loops (bounded retries)
- Typed shared state across deterministic Python/ML nodes and LLM reasoning nodes
- Durable checkpointing in PostgreSQL for crash recovery and multi-step human-in-the-loop (HITL) pause/resume
- Model-provider independence (Gemini primary, swappable via config)

## Options Considered
1. **LangGraph** (+ LangChain Core)
2. **OpenAI Agents SDK**
3. **Google ADK (Agent Development Kit)**
4. **CrewAI**
5. **Custom Python Orchestration**

## Comparison
- **LangGraph:** Explicit directed cyclic state machine (`StateGraph`), typed `State`, deterministic conditional edges, native `PostgresSaver` checkpointing, and `interrupt()` for HITL. Model-agnostic.
- **OpenAI Agents SDK:** Minimalist handoffs and tool calling, but ties idioms closely to OpenAI's API and lacks built-in Postgres checkpointing for multi-day HITL pauses.
- **Google ADK:** Strong multi-language and Vertex AI integration, but smaller cross-provider ecosystem and less explicit low-level graph state control than LangGraph.
- **CrewAI:** Fast role-based prototyping, but encourages autonomous persona chatter rather than strict deterministic analytical workflows.
- **Custom Python:** Full control, but requires rebuilding state serialization, retry loops, and HITL pause/resume infrastructure from scratch.

## Decision
Select **LangGraph** for stateful investigation and approval orchestration, keeping **3–4 focused LLM cognitive nodes** combined with **deterministic Python/SQL/ML nodes** (avoiding over-agentized multi-persona loops).

## Reason
LangGraph provides the exact balance of deterministic control flow, durable Postgres-backed state persistence, and clean HITL `interrupt()` semantics required for enterprise investigations and gated automation.

## Trade-offs
- Steeper learning curve (graph topology, reducer semantics, checkpoint schemas).
- Coupling to LangChain Core message/model abstractions (`BaseChatModel`).

## Revisit Conditions
Revisit if SentraOps evolves into cross-organization agent-to-agent (A2A) federation requiring Google ADK/A2A natively, or if workflows become purely linear ETL pipelines where plain Python suffices.
