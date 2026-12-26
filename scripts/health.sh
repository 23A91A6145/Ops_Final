#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

PORT="${OPS_PORT:-8787}"
WEB_PORT="${OPS_WEB_PORT:-5173}"
GATEWAY_URL="${OPS_GATEWAY_URL:-http://127.0.0.1:${PORT}}"
APP_URL="${GATEWAY_URL}/next/"
VITE_URL="http://127.0.0.1:${WEB_PORT}/next/"

FAILED=0
probe() {
  local label="$1"
  local url="$2"
  local required="${3:-required}"
  if body="$(curl -fsS --max-time 3 "$url" 2>/dev/null)"; then
    echo "$label OK   $url"
    if [[ "$label" == "Gateway" ]]; then
      echo "             $body"
    fi
  elif [[ "$required" == "optional" ]]; then
    echo "$label not running (optional)  $url"
  else
    echo "$label FAILED  $url" >&2
    FAILED=1
  fi
}

probe "Gateway" "${GATEWAY_URL}/healthz"
probe "Gateway version" "${GATEWAY_URL}/v1/ops/version"
probe "Built React app" "${APP_URL}"
probe "Vite dev server" "${VITE_URL}" optional

if [[ "$FAILED" != "0" ]]; then
  echo >&2
  echo "Hint: start the gateway with '.venv/bin/ops start --mock' or run 'npm run dev' (gateway + Vite)." >&2
  exit 1
fi
echo
echo "Ops is reachable at ${APP_URL} (or ${VITE_URL} while running npm run dev)."
