#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PORT="${OPS_E2E_PORT:-4321}"
TMPDIR="$(mktemp -d "${TMPDIR:-/tmp}/ops-pw-XXXXXX")"
CONFIG="$TMPDIR/config.yaml"
cat > "$CONFIG" <<YAML
version: 1
server:
  host: 127.0.0.1
  port: ${PORT}
  password: null
  allowed_hosts: [127.0.0.1, localhost, test]
auth:
  enabled: true
  local_token_delivery: false
studio:
  enabled: true
storage:
  sqlite: ${TMPDIR}/ops.db
  auth: ${TMPDIR}/auth.db
  memory: ${TMPDIR}/memory
  checkpoints: ${TMPDIR}/checkpoints
  uploads: ${TMPDIR}/uploads
  index: ${TMPDIR}/index.sqlite
  data_hub: ${TMPDIR}/hub.db
  router_lab: ${TMPDIR}/router_lab.jsonl
  explain_log: ${TMPDIR}/explain.jsonl
  bandit_stats: ${TMPDIR}/bandit.json
  success_model: ${TMPDIR}/success.json
  verification_log: ${TMPDIR}/verify.jsonl
  eval_reports: ${TMPDIR}/eval
  collector_log: ${TMPDIR}/collector.jsonl
  variables: ${TMPDIR}/vars.yaml
  research_cache: ${TMPDIR}/research.json
  gate: ${TMPDIR}/gate.json
  forecast_history: ${TMPDIR}/forecast.jsonl
  reports: ${TMPDIR}/reports
  update_cache: ${TMPDIR}/update.json
providers:
  mock:
    enabled: true
    kind: mock
    base_url: http://localhost:9999
    model: mock-model
    models: [mock-model]
    capabilities:
      chat: true
      stream: false
    limits: {}
YAML
exec "$ROOT/.venv/bin/python" -m ops.cli.main serve --config "$CONFIG" --host 127.0.0.1 --port "$PORT"
