#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

fail() {
  echo "error: $*" >&2
  exit 1
}

[[ -d node_modules ]] || fail "node_modules missing; run: bash scripts/setup.sh"
[[ -x .venv/bin/ops ]] || fail ".venv/bin/ops missing; run: bash scripts/setup.sh"
command -v curl >/dev/null 2>&1 || fail "curl is not on PATH"

bash "${ROOT}/scripts/ensure-local-config.sh"

PORT="${OPS_PORT:-8787}"
GATEWAY_URL="http://127.0.0.1:${PORT}"
APP_URL="${GATEWAY_URL}/next/"

echo "Building the React app..."
npm run build:web >/dev/null

if curl -fsS "${GATEWAY_URL}/healthz" >/dev/null 2>&1; then
  echo "Gateway already healthy at ${GATEWAY_URL}"
else
  echo "Starting mock gateway at ${GATEWAY_URL}..."
  .venv/bin/ops start --mock --port "$PORT" \
    || fail "could not start gateway on port ${PORT}; stop the other process or run with OPS_PORT=<port>"
  for _ in $(seq 1 40); do
    if curl -fsS "${GATEWAY_URL}/healthz" >/dev/null 2>&1; then
      break
    fi
    sleep 0.25
  done
  curl -fsS "${GATEWAY_URL}/healthz" >/dev/null 2>&1 \
    || fail "gateway did not become healthy at ${GATEWAY_URL}"
fi

curl -fsS -o /dev/null "${APP_URL}" || fail "app is not reachable at ${APP_URL}"
echo "Ops is ready: ${APP_URL}"
echo "Sign in or create the owner account: ${APP_URL}onboarding"
echo "Health check: npm run health"

if [[ -n "${DISPLAY:-}${WAYLAND_DISPLAY:-}" ]] && command -v xdg-open >/dev/null 2>&1; then
  xdg-open "${APP_URL}onboarding" >/dev/null 2>&1 &
elif command -v open >/dev/null 2>&1; then
  open "${APP_URL}onboarding" >/dev/null 2>&1 &
fi
