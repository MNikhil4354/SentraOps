"""Generate a secret-reference-only Cloud Run service manifest for a reviewer demo."""
import argparse
import json
import re


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--image-root", required=True)
    parser.add_argument("--tag", required=True)
    parser.add_argument("--service-account", required=True)
    parser.add_argument("--db-host", required=True)
    parser.add_argument("--db-name", required=True)
    parser.add_argument("--db-user", required=True)
    parser.add_argument("--db-readonly-user", default="nexusiq_readonly")
    parser.add_argument("--db-ca-secret", help="Secret Manager name of a database CA certificate")
    parser.add_argument("--model", default="gemini-3.5-flash-lite")
    args = parser.parse_args()
    if not re.fullmatch(r"[a-zA-Z0-9.-]+", args.db_host):
        parser.error("Use a PostgreSQL DNS hostname, not a connection URL.")
    if not re.fullmatch(r"[a-zA-Z0-9_.-]+", args.tag):
        parser.error("Invalid image tag.")
    if args.db_host.endswith(".pooler.supabase.com"):
        if not args.db_ca_secret:
            parser.error("Supabase pooler connections require --db-ca-secret.")
        for user in (args.db_user, args.db_readonly_user):
            if not re.fullmatch(r"[a-zA-Z0-9_]+\.[a-z0-9]+", user):
                parser.error("Supabase pooler users must be ROLE.PROJECT_REF.")
        if args.db_user.split(".")[-1] != args.db_readonly_user.split(".")[-1]:
            parser.error("Both database roles must use the same Supabase project ref.")
    if args.tag == "latest":
        parser.error("Use a commit-tagged image, not latest.")

    def literal(name: str, value: str) -> dict:
        return {"name": name, "value": value}

    def secret(name: str, secret_name: str) -> dict:
        return {"name": name, "valueFrom": {"secretKeyRef": {"name": secret_name, "key": "latest"}}}

    def image(name: str) -> str:
        return f"{args.image_root}/{name}:{args.tag}"

    def probe(port: int, path: str | None = None) -> dict:
        target = {"httpGet": {"port": port, "path": path}} if path else {"tcpSocket": {"port": port}}
        return {**target, "periodSeconds": 20, "timeoutSeconds": 5, "failureThreshold": 10}

    db_base = [
        literal("POSTGRES_HOST", args.db_host),
        literal("POSTGRES_PORT", "5432"),
        literal("POSTGRES_DB", args.db_name),
        literal("PGSSLMODE", "verify-full"),
        literal("PGSSLROOTCERT", "/secrets/db-ca/ca.crt" if args.db_ca_secret
                else "/etc/ssl/certs/ca-certificates.crt"),
        literal("POSTGRES_READONLY_USER", args.db_readonly_user),
        secret("POSTGRES_READONLY_PASSWORD", "sentraops-db-ro"),
        literal("APP_ENV", "production"),
        literal("OPS_EXECUTION_ENABLED", "false"),
    ]
    # The analytical and disabled ops sidecars do not receive the database write password.
    backend_env = db_base + [
        literal("POSTGRES_USER", args.db_user),
        secret("POSTGRES_PASSWORD", "sentraops-db-rw"),
        secret("GEMINI_API_KEY", "sentraops-gemini"),
        secret("API_AUTH_TOKEN", "sentraops-api-token"),
        secret("OPS_APPROVER_TOKEN", "sentraops-approver-token"),
        literal("DEMO_READONLY", "true"),
        literal("RATE_LIMIT_INVESTIGATIONS_PER_MIN", "1"),
        literal("RATE_LIMIT_DEFAULT_PER_MIN", "30"),
        literal("POSTGRES_POOL_MAX_SIZE", "3"),
        literal("CORS_ORIGINS", "https://demo.invalid"),
        literal("LLM_FAST_MODEL", args.model),
        literal("LLM_REASONING_MODEL", args.model),
        literal("LLM_TIMEOUT_SECONDS", "45"),
        literal("LLM_MAX_RETRIES", "0"),
        literal("MCP_TRANSPORT", "streamable-http"),
        literal("MCP_OLIST_INTEL_URL", "http://127.0.0.1:8001/mcp"),
        literal("MCP_OLIST_OPS_URL", "http://127.0.0.1:8002/mcp"),
    ]

    def container(name: str, env: list, memory: str, startup: dict) -> dict:
        return {
            "name": name, "image": image(name), "env": env,
            "resources": {"limits": {"cpu": "1", "memory": memory}},
            "startupProbe": startup,
        }

    gateway = container("gateway", [secret("API_AUTH_TOKEN", "sentraops-api-token")],
                        "512Mi", probe(8080, "/healthz"))
    gateway["ports"] = [{"name": "http1", "containerPort": 8080}]
    gateway["volumeMounts"] = [{"name": "demo-auth", "mountPath": "/secrets/demo-auth"}]
    service = {
        "apiVersion": "serving.knative.dev/v1",
        "kind": "Service",
        "metadata": {
            "name": "sentraops-demo",
            "annotations": {"run.googleapis.com/ingress": "all"},
        },
        "spec": {
            "template": {
                "metadata": {"annotations": {
                    "autoscaling.knative.dev/minScale": "0",
                    "autoscaling.knative.dev/maxScale": "1",
                    "run.googleapis.com/cpu-throttling": "true",
                    "run.googleapis.com/execution-environment": "gen2",
                    "run.googleapis.com/container-dependencies": json.dumps({
                        "gateway": ["backend"], "backend": ["intel", "ops"],
                    }),
                }},
                "spec": {
                    "serviceAccountName": args.service_account,
                    "containerConcurrency": 1,
                    "timeoutSeconds": 300,
                    "containers": [
                        gateway,
                        container("backend", backend_env, "1Gi", probe(8000, "/health")),
                        container("intel", db_base, "2Gi", probe(8001)),
                        container("ops", [literal("APP_ENV", "production"),
                                          literal("OPS_EXECUTION_ENABLED", "false")],
                                  "512Mi", probe(8002)),
                    ],
                    "volumes": [{
                        "name": "demo-auth",
                        "secret": {"secretName": "sentraops-demo-auth",
                                   "items": [{"key": "latest", "path": "htpasswd"}]},
                    }],
                },
            },
            "traffic": [{"percent": 100, "latestRevision": True}],
        },
    }
    if args.db_ca_secret:
        spec = service["spec"]["template"]["spec"]
        spec["volumes"].append({
            "name": "db-ca",
            "secret": {"secretName": args.db_ca_secret,
                       "items": [{"key": "latest", "path": "ca.crt"}]},
        })
        for entry in spec["containers"]:
            if entry["name"] in {"backend", "intel"}:
                entry["volumeMounts"] = [{"name": "db-ca", "mountPath": "/secrets/db-ca"}]
    print(json.dumps(service, indent=2))


if __name__ == "__main__":
    main()
