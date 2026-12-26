#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

fail() {
  echo "error: $*" >&2
  exit 1
}

[[ -d node_modules ]] || fail "node_modules missing; run: bash scripts/setup.sh"
[[ -x .venv/bin/python ]] || fail ".venv/bin/python missing; run: bash scripts/setup.sh"
[[ -x .venv/bin/ops ]] || fail ".venv/bin/ops missing; run: bash scripts/setup.sh"
command -v node >/dev/null 2>&1 || fail "node is not on PATH"
command -v npm >/dev/null 2>&1 || fail "npm is not on PATH"
command -v curl >/dev/null 2>&1 || fail "curl is not on PATH"

bash "${ROOT}/scripts/ensure-local-config.sh"

PYTHON_VERSION="$(.venv/bin/python -c 'import sys; print(sys.version.split()[0])')"
NODE_VERSION="$(node --version)"
.venv/bin/python -m ops.cli --version >/dev/null 2>&1 \
  || fail "Ops package is not importable with .venv/bin/python; run: bash scripts/setup.sh"
echo "Python: .venv/bin/python (${PYTHON_VERSION})"
echo "Node:   $(command -v node) (${NODE_VERSION})"

PORT="${OPS_PORT:-8787}"
WEB_PORT="${OPS_WEB_PORT:-5173}"
GATEWAY_URL="${OPS_GATEWAY_URL:-http://127.0.0.1:${PORT}}"
WEB_URL="http://127.0.0.1:${WEB_PORT}/next/"
STARTED=0

port_open() {
  timeout 1 bash -c "exec 3<>/dev/tcp/127.0.0.1/${1}" 2>/dev/null
}

cleanup() {
  if [[ "$STARTED" == "1" ]]; then
    echo
    echo "Stopping gateway..."
    .venv/bin/ops stop >/dev/null 2>&1 || true
  fi
}
trap cleanup EXIT INT TERM

if curl -fsS --max-time 2 "${GATEWAY_URL}/healthz" >/dev/null 2>&1; then
  echo "Gateway already healthy at ${GATEWAY_URL}"
else
  if port_open "$PORT"; then
    fail "port ${PORT} is in use but ${GATEWAY_URL}/healthz is not an Ops gateway; stop that process or set OPS_PORT to another port"
  fi
  echo "Starting gateway (mock) at ${GATEWAY_URL}..."
  .venv/bin/ops start --mock --port "$PORT" \
    || fail "could not start gateway on port ${PORT}; choose another with OPS_PORT=<port> or inspect .venv/bin/ops logs"
  STARTED=1
  for _ in $(seq 1 40); do
    if curl -fsS --max-time 1 "${GATEWAY_URL}/healthz" >/dev/null 2>&1; then
      break
    fi
    sleep 0.25
  done
  curl -fsS --max-time 1 "${GATEWAY_URL}/healthz" >/dev/null 2>&1 \
    || fail "gateway did not become healthy at ${GATEWAY_URL}; inspect .venv/bin/ops logs --lines 50"
fi

if curl -fsS --max-time 2 "${WEB_URL}" >/dev/null 2>&1; then
  echo "Frontend already running at ${WEB_URL}"
  exit 0
fi
if port_open "$WEB_PORT"; then
  fail "port ${WEB_PORT} is in use but ${WEB_URL} is not responding; stop that process or set OPS_WEB_PORT to another port"
fi

echo "Classic Studio: ${GATEWAY_URL}/app/"
echo "React app (dev): ${WEB_URL}"
echo "Health check:   npm run health"
echo "Press Ctrl-C to stop."

OPS_PORT="$PORT" OPS_WEB_PORT="$WEB_PORT" OPS_GATEWAY_URL="$GATEWAY_URL" npm run dev:web
