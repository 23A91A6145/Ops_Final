#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

fail() {
  echo "error: $*" >&2
  exit 1
}

[[ -x .venv/bin/pytest ]] || fail ".venv/bin/pytest missing; run: bash scripts/setup.sh"
[[ -d node_modules ]] || fail "node_modules missing; run: bash scripts/setup.sh"

echo "== Python tests =="
.venv/bin/pytest -o addopts="" -q

echo "== Studio tests =="
node --test web/studio/tests/*.test.js

echo "== Web tests =="
npm run test

echo "== E2E smoke (CDP) =="
npm run test:e2e

if [[ -d extensions/vscode/node_modules ]]; then
  echo "== VS Code extension tests =="
  (cd extensions/vscode && npm test)
else
  echo "== VS Code extension tests: skipped (run npm ci in extensions/vscode) =="
fi
