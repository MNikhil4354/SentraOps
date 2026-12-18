# SentraOps — Principal AI Engineer Interview Defense Guide

Use these concise answers to defend every major design choice in interviews.

## 1. Why LangGraph instead of CrewAI, OpenAI Agents SDK, or Google ADK?
- **Answer:** SentraOps runs stateful, auditable financial and operational investigations—not role-playing chats. LangGraph gives us explicit cyclic state machines (`StateGraph`), deterministic Python/SciPy nodes alongside LLM nodes, bounded loops (`iterations < 1`), and Postgres-backed checkpointing (`AsyncPostgresSaver`) for crash recovery and human-in-the-loop approvals, without locking into one LLM vendor.

## 2. Why only 3–4 cognitive LLM nodes instead of 8 specialist agents?
- **Answer:** Autonomous agent handoffs multiply latency, token burn, and compounding hallucinations. Arithmetic, statistical significance (Welch's t-test), variance decomposition, and ML risk scoring belong in deterministic Python/SQL nodes—never inside LLM prompts.

## 3. Why MCP (`olist-intel` & `olist-ops`) instead of plain FastAPI functions?
- **Answer:** MCP separates the **AI Host** from the **Tool Boundary** over standardized JSON-RPC (`stdio` locally, `Streamable HTTP` in Cloud Run). `olist-intel` holds only the `nexusiq_readonly` DB credential; `olist-ops` is isolated to idempotent writes gated by backend RBAC. Tools are dynamically discoverable (`tools/list`) and reusable across clients.

## 4. Why `pgvector` + PostgreSQL FTS (RRF) instead of Pinecone or Qdrant?
- **Answer:** Enterprise investigations combine semantic meaning (*"package never arrived"* in Portuguese reviews) with exact IDs (`POL-SLA-01`, `order_id`). Putting `pgvector` HNSW and `tsvector` GIN inside PostgreSQL lets us run Reciprocal Rank Fusion (`1 / (60 + rank)`) in a single ACID transaction with zero dual-write sync pipelines until scale exceeds ~5M–10M chunks.

## 5. How do you guarantee an LLM cannot bypass SQL or write security?
- **Answer:** Defense in depth independent of prompts:
  1. **Read path:** `sqlglot` AST parser (single `SELECT`/`WITH`, no system catalogs, clamped `LIMIT`) + PostgreSQL `nexusiq_readonly` role + `statement_timeout`.
  2. **Write path:** Backend RBAC (`ops_manager` required, `403` otherwise) + canonical SHA-256 `parameter_hash` verification + `idempotency_key` deduplication + PostgreSQL `BEFORE UPDATE OR DELETE` trigger on `audit_logs`.

## 6. How did you prevent target leakage in the Predictive Risk ML model?
- **Answer:** We split strictly out-of-time (pre-`2018-07` train, `2018-07`–`2018-08` holdout) and excluded post-approval timestamps (`order_delivered_carrier_date`, `order_delivered_customer_date`). We track **PR-AUC** (`0.1199` vs `7.48%` base rate) alongside **ROC-AUC** (`0.6485`) because late deliveries are an imbalanced class.
