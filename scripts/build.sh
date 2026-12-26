#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

fail() {
  echo "error: $*" >&2
  exit 1
}

[[ -d node_modules ]] || fail "node_modules missing; run: bash scripts/setup.sh"

echo "== Building React app =="
npm run build:web

echo "== Building docs site =="
if [[ -x .venv/bin/python ]]; then
  .venv/bin/python scripts/build_docs_site.py
else
  python3 scripts/build_docs_site.py
fi

echo "Build complete."
echo "  React app: apps/web/dist (served at /next when present)"
echo "  Docs:      build/docs-site"
