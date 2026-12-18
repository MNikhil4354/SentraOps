# SentraOps: review and learning guide

## Run locally (Windows PowerShell)
From the project root, copy `.env.example` to `.env` and configure a fresh Gemini key and model IDs available to your account. Keep development database credentials consistent with `infra/postgres/init.sql`. Install Docker Desktop, Python 3.12, uv and Node.js 22 first.

```powershell
Copy-Item .env.example .env
# Edit .env before proceeding
 docker compose --env-file .env -f infra/docker-compose.yml up -d
cd backend
uv sync
uv run python -m nexusiq.db.migrate
uv run python data_seed/download_olist.py
uv run python data_seed/ingest_olist.py
uv run python -m nexusiq.rag.ingest --review-limit 1500
uv run nexusiq-api
```
In a second terminal from the project root:
```powershell
cd frontend
npm ci
npm run dev
```
Open http://localhost:5173 and http://127.0.0.1:8000/docs. Check /health before investigating. Download the Olist data separately if the downloader requires Kaggle credentials. The first embedding model download needs internet access.

## Demonstration
1. Ask why revenue fell in the latest historical month (August 2018). Inspect GMV, AOV, volume, competing hypotheses and evidence.
2. Ask which states breach delivery SLA. Policies are simulated, not actual Olist internal policy.
3. Open Predictive Risk. Explain chronological train/test split, ROC-AUC and PR-AUC; do not call AUC accuracy.
4. Propose an intervention and inspect approval and audit history locally. This is a simulated database action, not a real company integration.

## Code reading order
- `frontend/src/App.tsx` and `api/client.ts`: UI and HTTP requests.
- `backend/src/nexusiq/main.py`, `serve.py`, `api/investigation_routes.py`: startup, routing, persistence.
- `agents/investigation_graph.py`: plan -> gather_evidence -> statistical_analysis -> synthesize -> optional follow_up_sql -> synthesize -> END. Shared typed state and bounded loop.
- `llm/gateway.py`: Gemini via LangChain, configurable model tiers; other providers not implemented.
- `mcp_clients/manager.py` and `mcp_servers/olist_intel/server.py`: MCP connections and read-only tools.
- `rag/retriever.py`, `embeddings.py`, `ingest.py`: vector and lexical retrieval with reciprocal rank fusion.
- `analytics/stats_engine.py`: deterministic statistical analysis.
- `ml/delivery_risk.py`: logistic regression and anomaly detection.
- `core/approvals.py`, `api/ops_routes.py`, `mcp_servers/olist_ops/server.py`: approval and execution demonstration.
- `.github/workflows/ci.yml`: lint, typecheck, unit tests, frontend build. No automatic deployment.

## Interview pitch
SentraOps is an enterprise intelligence prototype that combines historical e-commerce data, stateful AI investigation, deterministic analytics, hybrid RAG, predictive risk and simulated approval-controlled interventions. LangGraph controls the workflow; Gemini plans and synthesizes; MCP exposes reusable tools; PostgreSQL stores structured records and vectors. I chose a single database to reduce operational complexity. The current demo is not production-ready.

## Review changes and limits
Added dashboard hero and historical/demo labeling, keyboard focus styles, approval tab error handling, configurable CORS and a portable API-key error message. Original architecture preserved. Python syntax compilation passed. Frontend build was blocked by missing cached npm dependencies; live Gemini, database, Docker, and integration tests were not verified. Raw CSVs and environment secrets excluded from revised source ZIP. Do not deploy publicly until real authentication, server-derived roles, tenant isolation, rate limits, secret management, and approval recovery are implemented and tested. CORS is not authentication. Verify model IDs with your provider. README metrics are reported results, not independently reproduced. Outcome measurement is a product goal, not a verified complete implementation. Olist data license and attribution must be respected.
