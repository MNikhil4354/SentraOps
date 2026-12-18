#!/bin/sh
set -eu
# Hex only: prevents config injection when the official Nginx entrypoint renders envsubst.
case "${API_AUTH_TOKEN:-}" in
  ''|*[!0-9a-fA-F]*) echo "Missing or invalid demo API token" >&2; exit 1 ;;
esac
[ "${#API_AUTH_TOKEN}" -ge 32 ] || { echo "Demo API token is too short" >&2; exit 1; }
[ -s /secrets/demo-auth/htpasswd ] || { echo "Missing demo authentication file" >&2; exit 1; }
