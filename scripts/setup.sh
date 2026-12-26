#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

fail() {
  echo "error: $*" >&2
  exit 1
}

command -v node >/dev/null 2>&1 || fail "node is required (>=20.19)"
command -v npm >/dev/null 2>&1 || fail "npm is required"
command -v python3 >/dev/null 2>&1 || fail "python3 is required"

node -e 'const [a, b] = process.versions.node.split(".").map(Number); process.exit(a > 20 || (a === 20 && b >= 19) ? 0 : 1)' \
  || fail "node >=20.19 is required (found $(node -v))"

echo "Installing JavaScript workspaces..."
npm install --no-audit --no-fund

if [[ ! -d .venv ]]; then
  echo "Creating Python virtualenv..."
  python3 -m venv .venv
fi

echo "Installing Python package (editable, with dev extras)..."
.venv/bin/python -m pip install --upgrade pip >/dev/null
.venv/bin/python -m pip install -e ".[dev]"

bash "${ROOT}/scripts/ensure-local-config.sh"

echo
echo "Setup complete."
echo "  Start both apps:  bash scripts/dev.sh"
echo "  Frontend only:    npm run dev:web"
echo "  Classic Studio:   http://127.0.0.1:8787/app/"
echo "  React app:        http://127.0.0.1:5173/next/"
