"""Offline checks for Cloud Run manifest generation and certificate wiring."""
import json
import subprocess
import sys
import unittest
from pathlib import Path

SCRIPT = Path(__file__).with_name("render_service.py")
BASE = [
    sys.executable, str(SCRIPT), "--image-root", "example-docker.pkg.dev/test/demo",
    "--tag", "abc123", "--service-account", "demo@example.iam.gserviceaccount.com",
    "--db-host", "aws-1-ap-south-1.pooler.supabase.com", "--db-name", "postgres",
    "--db-user", "sentraops_app.example", "--db-readonly-user", "nexusiq_readonly.example",
]


class TestSupabaseManifest(unittest.TestCase):
    def test_requires_certificate(self):
        result = subprocess.run(BASE, capture_output=True, text=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("require --db-ca-secret", result.stderr)

    def test_certificate_and_roles_are_private(self):
        result = subprocess.check_output(BASE + ["--db-ca-secret", "sentraops-db-ca"], text=True)
        spec = json.loads(result)["spec"]["template"]["spec"]
        containers = {item["name"]: item for item in spec["containers"]}
        self.assertEqual([name for name, item in containers.items() if "ports" in item], ["gateway"])
        for name in ("backend", "intel"):
            container = containers[name]
            env = {item["name"]: item for item in container["env"]}
            self.assertEqual(env["PGSSLMODE"]["value"], "verify-full")
            self.assertEqual(env["PGSSLROOTCERT"]["value"], "/secrets/db-ca/ca.crt")
            self.assertEqual(env["POSTGRES_READONLY_USER"]["value"], "nexusiq_readonly.example")
            self.assertIn({"name": "db-ca", "mountPath": "/secrets/db-ca"}, container["volumeMounts"])
        self.assertNotIn("POSTGRES_PASSWORD", {item["name"] for item in containers["intel"]["env"]})
        self.assertNotIn("volumeMounts", containers["ops"])
        self.assertIn("sentraops-db-ca", [v["secret"]["secretName"] for v in spec["volumes"]])


if __name__ == "__main__":
    unittest.main()
