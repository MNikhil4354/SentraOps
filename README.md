# SentraOps — Enterprise Agentic Intelligence & Operations Platform

> **From Intelligence to Action**

**SentraOps** is an evidence-backed enterprise intelligence and approval-gated operations prototype built on real-world e-commerce operations data (**Olist Brazilian E-Commerce**, historical dataset spanning `2016-09` through `2018-08`).

> **Research Demo Notice:** SentraOps operates on historical Olist data (`2016–2018`) with simulated operational policies (`POL-SLA-01`, `POL-LOG-02`, `POL-CX-03`, `POL-REV-04`) and simulated database-backed execution actions. It is not a live enterprise ERP/WMS system.

---

## Key Features

- **Operations Overview Dashboard:** Tracks monthly GMV, order count, Average Order Value (AOV), month-over-month GMV variance, and regional late-delivery SLA compliance (`12%` ceiling) directly from PostgreSQL via read-only MCP tools.
- **Agentic AI Investigation Workspace:** Stateful LangGraph workflow (`Query Classification` → `Evidence Gathering` → `Statistical Analysis` → `Report Synthesis` → `Investigation Completed`) with competing hypothesis evaluation, evidence citations, and persisted thread checkpoints.
- **Cross-Lingual Hybrid RAG:** Reciprocal Rank Fusion (RRF) over `pgvector` HNSW semantic search and PostgreSQL `tsvector` GIN full-text search across English SOP policies and Portuguese customer reviews.
- **Predictive Risk & Anomaly Detection:** Out-of-time `LogisticRegression` pre-shipment delay scoring (`2018-07`–`2018-08` holdout) and daily `IsolationForest` anomaly flagging.
- **Parameter-Bound Human Approval Gate:** Canonical SHA-256 `parameter_hash` verification, backend RBAC (`ops_manager` vs `analyst`), idempotency keys, and an immutable trigger-enforced `audit_logs` ledger.

---

## Technology Stack

| Layer | Technologies |
| :--- | :--- |
| **Frontend** | React 19, TypeScript, Vite 6, Tailwind CSS v4, Recharts, Lucide React |
| **Backend API** | Python 3.12, FastAPI, Pydantic v2, Uvicorn, OpenTelemetry, `structlog` |
| **AI & Orchestration** | LangGraph (`AsyncPostgresSaver`), LangChain (`LLMGateway`), Google Gemini (`ChatGoogleGenerativeAI`), FastEmbed (`paraphrase-multilingual-MiniLM-L12-v2`) |
| **Tool Protocol & Guardrails** | Model Context Protocol (`mcp`), `sqlglot` AST SQL validator, sliding-window rate limiter |
| **Analytics & ML** | SciPy (Welch's t-test), NumPy, Pandas, Scikit-learn (`LogisticRegression`, `IsolationForest`) |
| **Database** | PostgreSQL 16 + `pgvector` (HNSW) + PostgreSQL Full-Text Search (GIN) |
| **Containers & CI/CD** | Docker, Docker Compose, Nginx 1.27, GitHub Actions, `uv`, `ruff`, `mypy`, `pytest` |

---

## System Architecture

```mermaid
flowchart LR
    UI["React 19 + TypeScript + Tailwind + Recharts"] -->|REST / CORS / Bearer Auth| API["FastAPI + Pydantic v2 + Rate Limiter + RBAC"]
    API --> Graph["LangGraph Investigation Engine (AsyncPostgresSaver)"]
    API --> ML["Scikit-learn Delivery Risk & Isolation Forest"]
    API --> Gate["SHA-256 Approval Gate + Audit Log"]
    Graph -->|LLMGateway / LangChain| LLM["Gemini (3.5-flash / 3.5-flash-lite)"]
    Graph -->|MCP stdio / Streamable HTTP| IntelMCP["olist-intel MCP Server (Read-Only)"]
    Gate -->|MCP stdio / Streamable HTTP| OpsMCP["olist-ops MCP Server (Idempotent Write)"]
    IntelMCP -->|"sqlglot AST + nexusiq_readonly"| DB[("PostgreSQL 16 + pgvector + FTS GIN")]
    OpsMCP -->|"Approval Check + Idempotency Key + Trigger Audit"| DB
```

### LangGraph Investigation Workflow

```mermaid
flowchart LR
    Start(["START"]) --> Plan["plan_node (Query Classification)"]
    Plan --> Gather["gather_evidence_node (MCP SQL + Hybrid RAG)"]
    Gather --> Stats["statistical_analysis_node (SciPy Variance + Welch t-test + SLA)"]
    Stats --> Synth["synthesize_node (Evidence-Backed Report)"]
    Synth -->|"needs_follow_up_sql && iter < 1"| FollowUp["follow_up_sql_node (AST-Guarded SQL)"]
    FollowUp --> Synth
    Synth -->|"Completed"| End(["END"])
```

---

## Core Engineering Components

1. **LangGraph Orchestration (`backend/src/nexusiq/agents/investigation_graph.py`):**
   - Stateful `InvestigationState` checkpointed per thread in PostgreSQL via `AsyncPostgresSaver`.
   - `plan_node` classifies the question (`revenue_variance`, `delivery_sla`, `customer_satisfaction`, `general`) and anchors time windows to `OLIST_AS_OF_DATE`. User input is isolated inside `<user_question>` delimiters to mitigate prompt injection.
   - `gather_evidence_node` executes read-only MCP metric tools and Hybrid RAG queries concurrently via `asyncio.gather`.
   - `statistical_analysis_node` runs deterministic Python/SciPy analytics (`decompose_revenue_variance`, `evaluate_delivery_sla_breaches`, and `run_welch_ttest_order_values`).
   - `synthesize_node` generates structured `InvestigationReport` hypotheses, root causes, uncertainties, recommendations, and citations, with a bounded optional follow-up SQL loop (`iterations < 1`).
2. **LangChain LLM Gateway (`backend/src/nexusiq/llm/gateway.py`):**
   - Isolates model provider configuration behind `BaseChatModel` (`fast` and `reasoning` tiers) with bounded `timeout` (`LLM_TIMEOUT_SECONDS`) and `max_retries` (`LLM_MAX_RETRIES`), plus `asyncio.wait_for` guards in graph nodes.
3. **Model Context Protocol (`mcp_servers/`):**
   - `olist-intel`: Read-only intelligence server exposing `get_monthly_revenue_trend`, `get_delivery_performance_by_state`, `get_category_revenue_drivers`, `run_readonly_sql`, `search_enterprise_knowledge`, and `olist://schema/overview`. Queries run as `nexusiq_readonly` inside `SET TRANSACTION READ ONLY` with `5000ms` statement timeout and `sqlglot` AST validation blocking mutations, `SELECT INTO`, system catalogs (`pg_catalog`, `information_schema`, `pg_*`), and dangerous functions (`pg_sleep`, `current_setting`, `dblink`, `lo_*`, `version`).
   - `olist-ops`: Write-gated operations server supporting `idempotency_key` replay protection and verifying that the target `approval_id` exists in `approval_requests` with status `approved` or `executed` before writing to `operational_actions`.
   - Supports both `stdio` (local development) and `streamable-http` (Docker / Cloud Run) transports.
4. **Cross-Lingual Hybrid RAG (`backend/src/nexusiq/rag/`):**
   - Single-query PostgreSQL CTE fusing `pgvector` HNSW cosine similarity (`paraphrase-multilingual-MiniLM-L12-v2`, 384-dim) and PostgreSQL `tsvector` GIN full-text search via **Reciprocal Rank Fusion (RRF)** across SOP policies and Portuguese customer reviews.
5. **Out-of-Time Predictive ML & Anomaly Detection (`backend/src/nexusiq/ml/delivery_risk.py`):**
   - `LogisticRegression` (`StandardScaler` + `OneHotEncoder`) trained strictly on pre-`2018-07` delivered orders using pre-shipment features only and evaluated on `2018-07`–`2018-08` holdout orders (zero target leakage), paired with `IsolationForest` daily anomaly detection.
6. **Parameter-Bound Human Approval Gate & Append-Only Audit Log (`backend/src/nexusiq/core/approvals.py`, `api/ops_routes.py`):**
   - Every proposed intervention is bound to a canonical SHA-256 `parameter_hash` and `idempotency_key`.
   - Decisions use `SELECT ... FOR UPDATE` row locking to prevent race conditions, verify `parameter_hash` before execution (`409 Conflict` on tampering), enforce backend RBAC (`ops_manager`/`admin` vs `403` for `analyst`), and fail safely (`status='failed'`) if downstream execution errors.
   - `audit_logs` is protected by PostgreSQL trigger `trg_audit_logs_immutable` (`BEFORE UPDATE OR DELETE`).

---

## Local Setup Instructions

### Prerequisites
- Docker Desktop (PostgreSQL 16 + `pgvector`)
- Python 3.12+ and [`uv`](https://docs.astral.sh/uv/)
- Node.js 22+ and `npm`
- A valid Gemini API key (`GEMINI_API_KEY`) for live AI investigations

### Option A: Local Development (Recommended for Iteration)

1. **Configure environment and start PostgreSQL:**
   ```powershell
   Copy-Item .env.example .env
   # Edit .env and set GEMINI_API_KEY=...
   docker compose --env-file .env -f infra/docker-compose.yml up -d postgres
   ```

2. **Install backend, run migrations, and ingest Olist + RAG corpus:**
   ```powershell
   cd backend
   uv sync
   uv run python -m nexusiq.db.migrate
   uv run python data_seed/download_olist.py
   uv run python data_seed/ingest_olist.py
   uv run python -m nexusiq.rag.ingest --review-limit 1500
   ```

3. **Run Backend (Terminal 1 — uses Windows `SelectorEventLoop` for `psycopg`):**
   ```powershell
   cd backend
   uv run nexusiq-api
   ```

4. **Run Frontend (Terminal 2):**
   ```powershell
   cd frontend
   npm ci
   npm run dev
   ```
   Open `http://localhost:5173` (UI) and `http://127.0.0.1:8000/docs` (OpenAPI).

### Option B: Full Containerized Stack (`Docker Compose`)

```powershell
Copy-Item .env.example .env
# Edit .env and set GEMINI_API_KEY=...
docker compose --env-file .env -f infra/docker-compose.yml up --build -d
```
Services started with health checks and startup ordering (`postgres` -> `olist-intel-mcp` & `olist-ops-mcp` -> `backend` -> `frontend`):
- Frontend: `http://localhost:5173`
- Backend API: `http://127.0.0.1:8000`
- `olist-intel` MCP (`streamable-http`): `http://127.0.0.1:8001/mcp`
- `olist-ops` MCP (`streamable-http`): `http://127.0.0.1:8002/mcp`

*(Existing PostgreSQL data in named volume `nexusiq_pgdata` is preserved across restarts.)*

### Option C: Public Portfolio Demo Mode (`OPS_EXECUTION_ENABLED=false`)

To run the containerized stack as a safe public/portfolio showcase with operational mutations disabled and stricter rate limits:
```powershell
Copy-Item .env.demo.example .env
# Edit .env with strong passwords, tokens, CORS_ORIGINS, and GEMINI_API_KEY
docker compose --project-name infra --env-file .env -f infra/docker-compose.yml -f infra/docker-compose.demo.yml up -d
```
In this mode, `POST /ops/approvals/{id}/decide` with `"decision": "approve"` returns `403 Forbidden` (`Operational execution is disabled in this environment`), while read-only analytics, investigations, predictive ML, and audit-log inspection remain available.

---

## API Documentation

| Method & Path | Purpose | Auth / Protections |
| :--- | :--- | :--- |
| `GET /` | Service discovery metadata | Public |
| `GET /health` | DB + `pgvector` readiness (`200` / `503`) | Public |
| `GET /metrics/overview` | Monthly GMV/AOV series & state SLA metrics (`?refresh=true` bypasses TTL cache) | Bearer token if `API_AUTH_TOKEN` set |
| `POST /investigations` | Run LangGraph investigation & persist report + checkpoints | Bearer token (if set) + sliding-window rate limit |
| `GET /investigations` | List persisted investigations (`limit` 1–100) | Bearer token (if set) |
| `GET /investigations/{id}` | Fetch full persisted investigation report | Bearer token (if set) + ID validation |
| `GET /predictions/delivery-risk` | Train/serve out-of-time ML predictions & anomalies (`?refresh=true`) | Bearer token (if set) + rate limit on refresh |
| `GET /mcp/tools` | Discover `olist-intel` MCP tools | Bearer token (if set) |
| `GET /mcp/resources/schema` | Read `olist://schema/overview` MCP resource | Bearer token (if set) |
| `POST /mcp/tools/{tool_name}` | Invoke allowlisted read-only MCP tool | Allowlist + Bearer token (if set) + rate limit |
| `POST /ops/approvals` | Stage SHA-256 parameter-bound approval request | Bearer token (if set) + rate limit |
| `GET /ops/approvals` | List approval queue | Bearer token (if set) |
| `POST /ops/approvals/{id}/decide` | Approve/reject & execute via `olist-ops` MCP | RBAC (`ops_manager`) + `OPS_APPROVER_TOKEN` in staging/prod + SHA-256 check |
| `GET /ops/audit-logs` | Read append-only audit trail | Bearer token (if set) |

---

## Testing, Linting, & Verification

```powershell
cd backend
uv run pytest tests/unit -v
uv run pytest tests/integration tests/evals -v
uv run ruff check src tests data_seed ../mcp_servers
uv run mypy --explicit-package-bases src tests ../mcp_servers/olist_intel/server.py ../mcp_servers/olist_ops/server.py

cd ../frontend
npm run build
```

---

## Verified Evaluation & Test Results

- **Backend Automated Suite (`ruff`, `mypy`, `pytest`):**
  - `ruff check` (`src`, `tests`, `data_seed`, `mcp_servers`): passed (`0` errors)
  - `mypy` (`51` source files): passed (`0` issues)
  - `pytest tests/unit tests/integration tests/evals -v`: **67/67 passed** against live PostgreSQL + `pgvector` (`47` unit tests, `16` integration tests, `4` golden eval scenarios)
- **Live Containerized Stack Verification (`streamable-http` MCP + Gemini + Docker Compose):**
  - August 2018 revenue investigation (`inv_893ad49f7bc4`): surfaced `-42,810.07` BRL (`-4.12%`) GMV change (`1,039,783.58` -> `996,973.51` BRL) with `12` unique Hybrid RAG chunks and verified policy/review citations
  - Out-of-time ML delivery risk (`GET /predictions/delivery-risk`): **`ROC-AUC 0.6485`** across `12,507` holdout orders
  - Approval RBAC & tamper guard: `403 Forbidden` for `analyst`, `409 Conflict` on tampered `parameter_hash`, `200` executed via `olist-ops` MCP for `ops_manager`
  - `/metrics/overview` latency: `3156.4ms` cold (`streamable-http` MCP), `11.0ms` warm (TTL cache)
- **Frontend Production Build (`npm run build`):** Passed cleanly (`240.11 kB` main entry chunk, lazy-loaded route chunks, `0` TypeScript errors)

---

## Security & Known Limitations

- **Authentication & Role Escalation Protection:** In `development`/`test` without `OPS_APPROVER_TOKEN`, the frontend's `Acting Role` selector (`X-User-Role`) remains enabled for local RBAC testing. In `staging`/`production` (or when `OPS_APPROVER_TOKEN` is set), client-supplied `X-User-Role` headers cannot grant approver rights; `API_AUTH_TOKEN`, `OPS_APPROVER_TOKEN`, non-default DB passwords, and non-wildcard `CORS_ORIGINS` are enforced at startup (`app_env=production` refuses to boot with insecure defaults).
- **Dataset Scope:** Historical Olist data covers `2016-09` through `2018-08` (`OLIST_AS_OF_DATE=2018-08-31`) and lacks COGS/margin, warehouse inventory stockouts, and marketing spend tables.
- **Simulated Operations:** `olist-ops` records approved interventions idempotently into PostgreSQL (`operational_actions`) rather than calling live external carrier or seller APIs.

---

## Deployment

For Google Cloud Run + Cloud SQL (`pgvector`) + Secret Manager deployment steps, see [docs/deployment-cloud-run.md](docs/deployment-cloud-run.md). Ensure `APP_ENV=production`, `API_AUTH_TOKEN`, `OPS_APPROVER_TOKEN`, strong PostgreSQL passwords, and explicit `CORS_ORIGINS` are configured via Secret Manager before exposing any endpoint.

### Publishing to GitHub (`SentraOps`)

Create an empty public repository named `SentraOps` on GitHub, then push `main`:
```powershell
git remote add origin https://github.com/<your-github-username>/SentraOps.git
git push -u origin main
```
