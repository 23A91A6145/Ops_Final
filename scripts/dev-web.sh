#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

PORT="${OPS_PORT:-8787}"
GATEWAY_URL="${OPS_GATEWAY_URL:-http://127.0.0.1:${PORT}}"

if ! curl -fsS --max-time 2 "${GATEWAY_URL}/healthz" >/dev/null 2>&1; then
  echo "warning: gateway is not reachable at ${GATEWAY_URL}; Vite proxy requests will fail." >&2
  echo "         start it with: .venv/bin/ops start --mock --port ${PORT}" >&2
  echo "         or run both services with: npm run dev" >&2
fi

OPS_GATEWAY_URL="$GATEWAY_URL" exec npm run dev -w @ops/web
