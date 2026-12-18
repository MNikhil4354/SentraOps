# Deploying SentraOps to Google Cloud Run

This guide outlines how to deploy SentraOps's containerized services (`infra/Dockerfile.backend`, `infra/Dockerfile.mcp`, `infra/Dockerfile.frontend`) onto **Google Cloud Run + Cloud SQL (PostgreSQL + pgvector) + Secret Manager**.

## 1. Prerequisites
- Google Cloud project with **Cloud Run**, **Artifact Registry**, **Cloud SQL Admin**, and **Secret Manager** APIs enabled.
- A **Cloud SQL for PostgreSQL 16** instance (`nexusiq`) with `CREATE EXTENSION IF NOT EXISTS vector;` and migrations `001`–`004` applied.
- Secrets stored in **Secret Manager**: `GEMINI_API_KEY`, `POSTGRES_PASSWORD`, `POSTGRES_READONLY_PASSWORD`.

## 2. Build & Push Container Images
```bash
PROJECT_ID="your-gcp-project"
REGION="us-central1"
REPO="${REGION}-docker.pkg.dev/${PROJECT_ID}/nexusiq"

docker build -f infra/Dockerfile.mcp --build-arg MCP_SERVER=olist_intel -t ${REPO}/olist-intel-mcp:latest .
docker build -f infra/Dockerfile.mcp --build-arg MCP_SERVER=olist_ops -t ${REPO}/olist-ops-mcp:latest .
docker build -f infra/Dockerfile.backend -t ${REPO}/nexusiq-backend:latest .
docker build -f infra/Dockerfile.frontend -t ${REPO}/nexusiq-frontend:latest .

docker push ${REPO}/olist-intel-mcp:latest
docker push ${REPO}/olist-ops-mcp:latest
docker push ${REPO}/nexusiq-backend:latest
docker push ${REPO}/nexusiq-frontend:latest
```

## 3. Deploy MCP Servers (`Streamable HTTP`)
Deploy `olist-intel-mcp` and `olist-ops-mcp` as **private internal Cloud Run services** (`--no-allow-unauthenticated` with IAM invoker restricted to the backend service account):
```bash
gcloud run deploy olist-intel-mcp \
  --image ${REPO}/olist-intel-mcp:latest \
  --region ${REGION} \
  --no-allow-unauthenticated \
  --port 8001
```

## 4. Deploy Backend & Frontend
Set `MCP_TRANSPORT=streamable-http` and `MCP_OLIST_INTEL_URL=https://<olist-intel-url>/mcp` on the backend Cloud Run service, attach the Cloud SQL Unix socket/VPC connector, and inject secrets from Secret Manager (`--set-secrets GEMINI_API_KEY=GEMINI_API_KEY:latest`).
