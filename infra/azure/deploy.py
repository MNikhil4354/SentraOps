"""Deploy the existing secure SentraOps reviewer demo on Azure Container Apps."""
import argparse
import getpass
import json
import os
import re
import secrets
import subprocess
import sys
import tempfile
from pathlib import Path

RENDERER = Path(__file__).resolve().parents[1] / "cloud-run" / "render_service.py"
IMAGE = "ghcr.io/mnikhil4354/sentraops"
APP = "sentraops-demo"
CPU = {"gateway": 0.25, "backend": 0.5, "intel": 1.0, "ops": 0.25}


def manifest(env_id, location, tag, host, project, model, values):
    # Reuse the reviewed Cloud Run configuration as the source of truth for
    # environment variables, mounts, startup checks, and service boundaries.
    source = json.loads(subprocess.check_output([
        sys.executable, str(RENDERER), "--image-root", IMAGE, "--tag", tag,
        "--service-account", "unused", "--db-host", host, "--db-name", "postgres",
        "--db-user", f"sentraops_app.{project}",
        "--db-readonly-user", f"nexusiq_readonly.{project}",
        "--db-ca-secret", "sentraops-db-ca", "--model", model,
    ], text=True))["spec"]["template"]["spec"]
    containers = []
    for item in source["containers"]:
        name = item["name"]
        env = [{
            "name": e["name"], **(
                {"secretRef": e["valueFrom"]["secretKeyRef"]["name"]}
                if "valueFrom" in e else {"value": e["value"]}
            )
        } for e in item["env"]]
        startup = item["startupProbe"].copy()
        # ACA startup/readiness checks protect against serving before sidecars listen.
        readiness = {**startup, "periodSeconds": 10, "failureThreshold": 3}
        container = {
            "name": name,
            "image": f"{IMAGE}:{name}-{tag}",
            "env": env,
            "resources": {"cpu": CPU[name], "memory": f"{CPU[name] * 2:g}Gi"},
            "probes": [{"type": "Startup", **startup},
                       {"type": "Readiness", **readiness}],
        }
        if item.get("volumeMounts"):
            container["volumeMounts"] = [
                {"volumeName": m["name"], "mountPath": m["mountPath"]}
                for m in item["volumeMounts"]
            ]
        containers.append(container)
    volumes = [{
        "name": volume["name"],
        "storageType": "Secret",
        "secrets": [{"secretRef": volume["secret"]["secretName"], "path": item["path"]}
                    for item in volume["secret"]["items"]]
    } for volume in source["volumes"]]
    required = {e["secretRef"] for c in containers for e in c["env"] if "secretRef" in e}
    required |= {s["secretRef"] for v in volumes for s in v["secrets"]}
    if required != set(values) or not all(values.values()):
        raise ValueError("Missing or unexpected deployment secrets.")
    return {
        "name": APP,
        "location": location,
        "type": "Microsoft.App/containerApps",
        "properties": {
            "managedEnvironmentId": env_id,
            "configuration": {
                "activeRevisionsMode": "Single",
                "secrets": [{"name": k, "value": v} for k, v in values.items()],
                "ingress": {
                    "external": False, "targetPort": 8080, "transport": "auto",
                    "allowInsecure": False, "traffic": [{"latestRevision": True, "weight": 100}],
                },
            },
            "template": {
                "containers": containers, "volumes": volumes,
                "scale": {"minReplicas": 0, "maxReplicas": 1},
            },
        },
    }


def prompt(label):
    value = getpass.getpass(label + ": ")
    if not value:
        raise SystemExit("Empty secret; deployment cancelled.")
    return value


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--group", default="sentraops-rg")
    parser.add_argument("--environment", default="sentraops-env")
    parser.add_argument("--tag", required=True, help="Full commit SHA from successful image build")
    parser.add_argument("--host", required=True)
    parser.add_argument("--project-ref", required=True)
    parser.add_argument("--ca", required=True, type=Path)
    parser.add_argument("--model", default="gemini-3.5-flash-lite")
    args = parser.parse_args()
    if not re.fullmatch(r"[a-f0-9]{40}", args.tag):
        parser.error("Use a full Git commit SHA.")
    if not re.fullmatch(r"[a-z0-9.-]+\.pooler\.supabase\.com", args.host):
        parser.error("Expected a Supabase pooler hostname.")
    if not re.fullmatch(r"[a-z0-9]+", args.project_ref):
        parser.error("Invalid project ref.")
    ca = args.ca.read_text(encoding="utf-8")
    if "-----BEGIN CERTIFICATE-----" not in ca:
        parser.error("Expected Supabase's PEM CA certificate.")
    env = json.loads(subprocess.check_output([
        "az", "containerapp", "env", "show", "--name", args.environment,
        "--resource-group", args.group, "--query", "{id:id,location:location}", "-o", "json",
    ], text=True))
    readonly = prompt("Supabase nexusiq_readonly password")
    app_pw = prompt("Supabase sentraops_app password")
    if readonly == app_pw:
        raise SystemExit("Use distinct database role passwords.")
    gemini = prompt("Gemini API key")
    password = prompt("Choose a new reviewer password (at least 16 characters)")
    if len(password) < 16 or "\n" in password:
        raise SystemExit("Reviewer password must be at least 16 characters.")
    if password != prompt("Confirm reviewer password"):
        raise SystemExit("Reviewer passwords did not match.")
    # Password goes to openssl on stdin, never in process arguments.
    hashed = subprocess.check_output(
        ["openssl", "passwd", "-6", "-stdin"], input=password + "\n", text=True
    ).strip()
    values = {
        "sentraops-db-ro": readonly,
        "sentraops-db-rw": app_pw,
        "sentraops-gemini": gemini,
        "sentraops-api-token": secrets.token_hex(32),
        "sentraops-approver-token": secrets.token_hex(32),
        "sentraops-db-ca": ca,
        "sentraops-demo-auth": f"reviewer:{hashed}\n",
    }
    body = manifest(env["id"], env["location"], args.tag, args.host, args.project_ref,
                    args.model, values)
    # JSON is valid YAML. The mode-0600 file is deleted even on failure.
    # Do not print it or pass secret values as CLI arguments.
    fd, filename = tempfile.mkstemp(prefix="sentraops-", suffix=".yaml")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as out:
            json.dump(body, out)
        print("Deploying a private, HTTPS-only reviewer app; this may take several minutes.",
              flush=True)
        result = subprocess.run([
            "az", "containerapp", "create", "--name", APP, "--resource-group", args.group,
            "--yaml", filename, "--only-show-errors", "--output", "none",
        ], capture_output=True, text=True)
        if result.returncode:
            # Azure CLI errors may include submitted request bodies. Do not emit them.
            raise SystemExit(f"Azure deployment failed (exit {result.returncode}). "
                             "Inspect the resource's deployment/revision status in Azure; "
                             "do not share request bodies or secrets.")
    finally:
        os.unlink(filename)
    print("Private deployment created. Verify revision health before enabling public ingress.")
    print("Reviewer username: reviewer (password is the one you chose).")


if __name__ == "__main__":
    main()
