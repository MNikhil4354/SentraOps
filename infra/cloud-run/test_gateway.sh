#!/usr/bin/env bash
# CI-only smoke test with a local fake upstream; never use these credentials in deployment.
set -euo pipefail
tmp=$(mktemp -d)
name=sentraops-gateway-ci
token=$(printf 'a%.0s' {1..64})
trap 'docker rm -f "$name" >/dev/null 2>&1 || true; kill "${mock:-}" 2>/dev/null || true; rm -rf "$tmp"' EXIT
printf 'reviewer:%s\n' "$(openssl passwd -apr1 demo-test-pass)" > "$tmp/htpasswd"
chmod 755 "$tmp"
chmod 644 "$tmp/htpasswd"
cat > "$tmp/mock.py" <<'PY'
from http.server import BaseHTTPRequestHandler, HTTPServer
class Mock(BaseHTTPRequestHandler):
    def do_GET(self):
        valid = (self.headers.get("Authorization") == "Bearer " + "a"*64
                 and self.headers.get("X-User-Role") == "analyst"
                 and not self.headers.get("X-Ops-Approver-Token"))
        self.send_response(200 if valid else 401)
        self.end_headers()
        self.wfile.write(self.path.encode())
    do_POST = do_GET
HTTPServer(("127.0.0.1", 8000), Mock).serve_forever()
PY
python3 "$tmp/mock.py" &
mock=$!
docker run -d --name "$name" --network host -e API_AUTH_TOKEN="$token" \
  -v "$tmp:/secrets/demo-auth:ro" sentraops-gateway:ci
for attempt in {1..30}; do
  if curl -fsS http://localhost:8080/healthz >/dev/null; then break; fi
  sleep 1
done
check() {
  expected="$1"; shift
  actual=$(curl -sS -o /dev/null -w '%{http_code}' "$@")
  if [ "$actual" != "$expected" ]; then
    echo "Expected $expected, got $actual"; docker logs "$name"; exit 1
  fi
}
base=http://localhost:8080
check 200 "$base/healthz"
check 200 "$base/"
check 200 "$base/api/metrics/overview"
# Query parameters cannot force a cache refresh or modify the upstream route.
[[ "$(curl -fsS "$base/api/metrics/overview?refresh=true")" == "/metrics/overview" ]]
check 405 -X POST "$base/api/metrics/overview"
check 401 "$base/reviewer"
check 401 "$base/api/health"
check 401 "$base/api/investigations"
check 401 "$base/api/investigations/inv_test"
check 401 "$base/api/predictions/delivery-risk"
check 401 "$base/api/ops/approvals"
check 401 "$base/api/ops/audit-logs"
check 403 "$base/api/docs"
check 200 -u reviewer:demo-test-pass "$base/reviewer"
check 200 -u reviewer:demo-test-pass "$base/api/health"
check 200 -u reviewer:demo-test-pass "$base/api/investigations"
check 200 -u reviewer:demo-test-pass "$base/api/predictions/delivery-risk"
check 200 -u reviewer:demo-test-pass "$base/api/ops/approvals"
asset=$(docker exec "$name" sh -c 'find /usr/share/nginx/html/assets -type f | head -n 1')
[[ -n "$asset" ]]
check 200 "$base${asset#/usr/share/nginx/html}"
check 200 -u reviewer:demo-test-pass -H 'X-User-Role: admin' -H 'X-Ops-Approver-Token: spoofed' "$base/api/metrics/overview"
check 403 -u reviewer:demo-test-pass "$base/api/mcp/tools"
check 405 -u reviewer:demo-test-pass -X POST "$base/api/ops/approvals"
check 403 -u reviewer:demo-test-pass -X POST "$base/api/ops/approvals/apr_test/decide"
check 403 -u reviewer:demo-test-pass -X POST -H 'Sec-Fetch-Site: cross-site' "$base/api/investigations"
check 200 -u reviewer:demo-test-pass -X POST -H 'Sec-Fetch-Site: same-origin' "$base/api/investigations"
check 429 -u reviewer:demo-test-pass -X POST -H 'Sec-Fetch-Site: same-origin' "$base/api/investigations"

# Reset rate buckets before checking an unauthenticated same-origin POST.
docker restart "$name" >/dev/null
for attempt in {1..30}; do
  if curl -fsS "$base/healthz" >/dev/null; then break; fi
  sleep 1
done
check 401 -X POST -H 'Sec-Fetch-Site: same-origin' "$base/api/investigations"
