# SentraOps — controlled portfolio demo on Cloud Run + Supabase

This is a deployment candidate, not a claim that it is already hosted. The public HTTPS entrypoint provides the full historical Olist demo without a login, including aggregate metrics, three preset investigations, predictive risk and read-only approvals/audit history. The gateway still blocks direct MCP/SQL, operational writes and refresh bypasses. Publish only a dedicated demo database containing no confidential records. The original local Docker Compose
and full-product experience are unchanged. The public demo includes real
analytics, predictive risk, and three preset LangGraph investigations. Completed
reports are reused; all operational writes and direct MCP/SQL access are blocked.
No private prompts should be stored in a shared demo. Read-only approval and audit
views remain; do not copy development records into them.

## Cost boundary

Use a dedicated Google Cloud project with request-based billing and a Supabase Free
database in a nearby region. Cloud Run has a free allowance, not a guaranteed
zero bill; Cloud Build, Artifact Registry, networking, Secret Manager, and Gemini
may incur usage charges. Check the account's free quota and set budget alerts
before any provisioning. A budget alert is not a spending cap. Enforce model
quotas, keep min instances 0 and max instances 1,
and stop the service if costs or traffic are unexpected. Don't upgrade Supabase just
because its free quota is reached.

The single Cloud Run revision contains a gateway (8080), backend (8000),
olist-intel (8001), and olist-ops (8002). Only gateway is exposed. The MCP
services use existing streamable HTTP over localhost, not externally exposed
URLs. PostgreSQL remains persistent outside the service and uses TLS verification.
The disabled ops sidecar does not receive write credentials or model keys.

## 1. Prepare fresh data (one-time; never clone a personal database)

1. Create a new Free Supabase project in Mumbai (or another region near Cloud Run), keep its Data API disabled, and choose **Session pooler**, port 5432, for IPv4 compatibility. Download the project CA certificate from Database Settings. Use the exact pooler hostname and project ref shown by Connect. Never publish database passwords.
2. Establish a verified TLS connection with psql:

   ```bash
   psql "host=POOLER_HOST port=5432 dbname=postgres user=postgres.PROJECT_REF sslmode=verify-full sslrootcert=/path/to/prod-ca-2021.crt" -W
   ```

3. As the database owner, create pgvector and two separate application roles. Use interactive `\password` prompts (do not store passwords in SQL query history).

   ```sql
   CREATE EXTENSION IF NOT EXISTS vector WITH SCHEMA extensions;
   CREATE ROLE nexusiq_readonly LOGIN NOINHERIT;
   \password nexusiq_readonly
   CREATE ROLE sentraops_app LOGIN NOINHERIT;
   \password sentraops_app
   GRANT USAGE ON SCHEMA public, extensions TO nexusiq_readonly, sentraops_app;
   ALTER ROLE nexusiq_readonly SET search_path TO public, extensions;
   ALTER ROLE sentraops_app SET search_path TO public, extensions;
   ```

   In a fresh checkout only, configure migration ownership with the pooler login `postgres.PROJECT_REF`. Use `POSTGRES_READONLY_USER=nexusiq_readonly.PROJECT_REF` and the dedicated read-only password. Set `PGSSLMODE=verify-full` and `PGSSLROOTCERT` to the downloaded trusted CA path. Never reuse the local development database password or unset verification. Set the session search path to `public,extensions` if needed before running migrations.

4. From backend/ in the fresh checkout only:

   ```bash
   uv sync --frozen
   uv run python -m nexusiq.db.migrate
   uv run python data_seed/download_olist.py
   uv run python data_seed/ingest_olist.py
   ```

   The ingestion script truncates analytics tables; never point it at a populated
   personal or production database. Only load the original published Olist
   dataset (respect its noncommercial license). Review the free-text reviews for
   accidental personal identifiers or secrets; redact or omit unsafe content before
   embedding. Inspect the supplied SOP documents. Then:

   ```bash
   uv run python -m nexusiq.rag.ingest --review-limit 1500
   ```

   Use the verified TLS pooler connection as the demo owner to run
   infra/cloud-run/restrict-demo-role.sql, followed by
   infra/cloud-run/supabase-app-grants.sql. This removes the MCP role's
   access to investigations, approvals and audit logs, and grants the
   separate runtime role access only to demo tables and checkpoint creation.
   Verify count of orders = 99441 for full original dataset; knowledge chunks
   > 0; history/approvals/audit/operational actions initially empty; vector
   extension present; database size below the Supabase Free database limit. Check the readonly role
   can query analytics but cannot UPDATE orders or SELECT investigations.
   Do not use real operational systems or personal datasets.

## 2. Provision secrets and build (Cloud Shell Bash)

Only run these commands after you explicitly accept the possibility of small
Google Cloud charges. Use a dedicated billing-enabled project and a clean
checkout containing **only tracked source files** (no local .env/data files).

```bash
PROJECT_ID="YOUR_DEDICATED_PROJECT_ID"
REGION="asia-south1"
gcloud config set project "$PROJECT_ID"
gcloud services enable run.googleapis.com artifactregistry.googleapis.com \
  cloudbuild.googleapis.com secretmanager.googleapis.com
gcloud artifacts repositories create sentraops --location="$REGION" \
  --repository-format=docker
gcloud iam service-accounts create sentraops-demo
SA="sentraops-demo@$PROJECT_ID.iam.gserviceaccount.com"
IMAGE_ROOT="$REGION-docker.pkg.dev/$PROJECT_ID/sentraops"
TAG="$(git rev-parse --short HEAD)"
```

Create these secrets in **Secret Manager** using the console or secure stdin.
Never paste them into GitHub, build arguments, frontend VITE variables or chat.

| Secret name | Value |
| --- | --- |
| sentraops-db-rw | Dedicated sentraops_app role password (not postgres owner) |
| sentraops-db-ca | Supabase CA certificate downloaded from Database Settings |
| sentraops-db-ro | Fresh analytics role password |
| sentraops-gemini | Dedicated quota-limited Gemini key |
| sentraops-api-token | Random 64-character hex token |
| sentraops-approver-token | Different random token, not shared with reviewers |
| sentraops-demo-auth | Legacy htpasswd secret retained for deployment compatibility; no longer required by the gateway |

The two tokens can be generated and stored without printing them:

```bash
openssl rand -hex 32 | tr -d '\n' | gcloud secrets create sentraops-api-token --data-file=-
openssl rand -hex 32 | tr -d '\n' | gcloud secrets create sentraops-approver-token --data-file=-
```

For the legacy compatibility secret, use a supported bcrypt htpasswd generator (Apache htpasswd -nB
reviewer prompts for the password). Pipe its output to Secret Manager without
committing the output. Keep the reviewer password in your own password manager.
Store only the hash file in Secret Manager. Grant the runtime service account
access only to the seven demo secrets:

```bash
for s in sentraops-db-rw sentraops-db-ro sentraops-db-ca sentraops-gemini sentraops-api-token \
         sentraops-approver-token sentraops-demo-auth; do
  gcloud secrets add-iam-policy-binding "$s" \
    --member="serviceAccount:$SA" --role="roles/secretmanager.secretAccessor"
done
gcloud builds submit --config=infra/cloud-run/cloudbuild.yaml \
  --substitutions="_IMAGE_ROOT=$IMAGE_ROOT,_TAG=$TAG" .
```

If the project uses a custom Cloud Build service account, give it only
permission necessary to write to this Artifact Registry repository; do not
grant broad owner/admin perms to the runtime identity. Use commit-specific
image tags and keep only required deployed/rollback images.

## 3. Deploy privately and validate

Set DB_HOST, DB_NAME, DB_USER from the fresh database. They are not passwords.
Set MODEL to a model supported by your actual Gemini account (the default is
the previously tested flash-lite model). The generated manifest references
Secret Manager; it does not include plaintext secrets.

```bash
DB_HOST="YOUR_SUPABASE_SESSION_POOLER_HOST"
DB_NAME="postgres"
DB_USER="sentraops_app.PROJECT_REF"
DB_RO_USER="nexusiq_readonly.PROJECT_REF"
MODEL="gemini-3.5-flash-lite"
python3 infra/cloud-run/render_service.py \
  --image-root "$IMAGE_ROOT" --tag "$TAG" --service-account "$SA" \
  --db-host "$DB_HOST" --db-name "$DB_NAME" --db-user "$DB_USER" \
  --db-readonly-user "$DB_RO_USER" --db-ca-secret sentraops-db-ca \
  --model "$MODEL" > /tmp/sentraops-service.json
gcloud run services replace /tmp/sentraops-service.json --region "$REGION"
URL="$(gcloud run services describe sentraops-demo --region "$REGION" --format='value(status.url)')"
echo "$URL"
```

Keep IAM authentication on until you verify the service. The deployer needs
Cloud Run invoker access to make a private smoke request. With IAM enabled,
use X-Serverless-Authorization for Cloud Run identity token; Authorization
must not contain application credentials. E.g.,

```bash
curl -f -H "X-Serverless-Authorization: Bearer $(gcloud auth print-identity-token)" "$URL/healthz"
curl -i -H "X-Serverless-Authorization: Bearer $(gcloud auth print-identity-token)" "$URL/"
curl -i -H "X-Serverless-Authorization: Bearer $(gcloud auth print-identity-token)" "$URL/reviewer"
curl -f -H "X-Serverless-Authorization: Bearer $(gcloud auth print-identity-token)" "$URL/api/health"
```

Expected: HTTP 200 for `/`, `/api/metrics/overview`, investigation history, predictions and read-only approval/audit APIs without gateway credentials; `/reviewer` also serves the public app. Database and pgvector must be connected.
Public overview queries ignore refresh arguments and have a shared rate ceiling; public
traffic can still wake the app and consume cloud/database quota. Verify all
analytics, prediction, starter investigations, knowledge citations and trace;
verify a repeated completed question reuses a saved result. Test custom
question rejection, forbidden approval proposal/decision, forbidden generic
MCP endpoint and forged privilege headers. Check CI, Cloud Run logs, latency, model
usage and Supabase storage. Cold-start RAG model downloads and prediction training
may need tuning before launch. Do not make the service public on failed checks.

After private validation and explicit approval to publish this public
demo, allow public invocation:

```bash
gcloud run services add-iam-policy-binding sentraops-demo --region "$REGION" \
  --member=allUsers --role=roles/run.invoker
```

The outer URL becomes reachable without a Google account or reviewer password. Confirm all four pages work in a fresh browser without login, verify only preset questions are accepted and operational writes remain forbidden. Public traffic can consume cloud/model quota; monitor costs and disable public access if abused. Do not publish internal credentials or confidential input in the demo.

To remove public access immediately:

```bash
gcloud run services remove-iam-policy-binding sentraops-demo --region "$REGION" \
  --member=allUsers --role=roles/run.invoker
```

Stopping public invocation does not delete stored images/secrets/database or
eliminate related storage charges. Review the billing dashboard after deployment.
This is a portfolio demo, not single sign-on or tenant-isolated enterprise hosting.
