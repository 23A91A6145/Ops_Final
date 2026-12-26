#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

fail() {
  echo "error: $*" >&2
  exit 1
}

[[ -d node_modules ]] || fail "node_modules missing; run: bash scripts/setup.sh"

echo "== Ruff lint =="
.venv/bin/ruff check .

echo "== Ruff format =="
.venv/bin/ruff format --check .

echo "== Mypy =="
.venv/bin/mypy src/ops

echo "== Web typecheck =="
npm run typecheck

echo "== Web lint =="
npm run lint
