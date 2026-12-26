# OPS Troubleshooting Guide

## Gateway fails to start or port 8787 is in use
- Check status: `.venv/bin/ops status` and `npm run health`.
- Stale PID file: if `ops doctor` reports `stale pid file` while port `8787` is available, run `.venv/bin/ops start --mock` (it cleans up safely) or inspect `.ops/logs/gateway.log`.
- Override port: `OPS_PORT=8788 npm run dev`.

## Vite dev server logs `ECONNREFUSED`
- Start the gateway first (`ops start --mock`), or use `npm run dev` to launch both together.

## `Verifier` / terminal returns `sandbox_status: "unavailable"`
- `VerifierConfig.sandbox_required` defaults to `true` and `allow_network` defaults to `false`.
- OPS **fails closed** when `bubblewrap` (`bwrap`) is missing or unprivileged user namespaces are disabled (common inside nested containers or restricted Ubuntu 24.04 AppArmor profiles).
- Verify on the host: `bwrap --ro-bind /usr /usr --ro-bind /lib /lib --ro-bind /lib64 /lib64 --unshare-net --die-with-parent -- /usr/bin/true`.
- **Do not** disable `sandbox_required` for untrusted code.

## `POST /v1/ops/workspace/rollback` returns `409 confirmation_required` or `409 rollback_conflict`
- `confirmation_required`: preview the change via `POST /v1/ops/workspace/rollback/preview`, then submit `confirm: true`.
- `rollback_conflict`: the file changed after the recorded edit; reload the file before retrying so newer work is not overwritten.

## `ops doctor` reports stale `limits.yaml` warnings
- Seed files in `limits.yaml.example` and `data_hub/seed/limits.yaml` currently carry `verified_on: 2026-11-30`.
- Re-verify numeric quotas against official provider docs before relying on them; never fabricate dates.

## Database backup & restore (SQLite)
```bash
.venv/bin/ops db integrity-check
.venv/bin/ops db backup /path/to/backup-ops.db
# Always test restore on a disposable copy first:
.venv/bin/ops db restore /path/to/backup-ops.db
```
- Back up `.ops/` carefully; exclude `.ops/keys/` from unencrypted backups.
- PostgreSQL is migration-smoke-only (`0003_optimizer_evaluations`), **not** a supported application runtime.

## Forgot local owner password
- Password recovery is out-of-band on the host:
  `.venv/bin/ops auth reset --email owner@example.com`

## Safe diagnostics
- Run `.venv/bin/ops doctor --config ops.yaml` (never prints API key values).
- Logs live under `.ops/logs/gateway.log`.
- Check Alembic revision: `.venv/bin/alembic current` (expected head: `0003_optimizer_evaluations`).
