# P06 review gate

- **Date:** 2026-12-18
- **Scope:** Database migrations, ownership columns, target entity schema, typed `/api/v1` façade, P06.1/P06.2 closure
- **Result:** **ACCEPTED locally** (P06.2 final closure, 2026-12-18). P07 may begin only after explicit acknowledgment.
- **Release state:** No commit, tag, push, deploy, or published artifact was created.
- **Audit rerun:** Re-verified 2026-12-18.

## Gate evidence

| Check | Command | Result |
|---|---|---|
| Python tests | `.venv/bin/pytest -o addopts="" -q` | **317 passed** |
| P06 tests | `.venv/bin/pytest -o addopts="" -q tests/unit/test_p06_data_api.py` | **16 passed** |
| Python lint | `.venv/bin/ruff check .` | pass |
| Python format | `.venv/bin/ruff format --check .` | pass (392 files formatted) |
| Python types | `.venv/bin/mypy src/ops` | pass (124 source files) |
| Web types | `npm run typecheck` | pass |
| Web lint | `npm run lint` | pass |
| Web tests | `npm run test` | **20 passed** (4 files) |
| Web build | `npm run build:web` | pass |
| Browser/a11y smoke | `npm run test:a11y` with local mock gateway on `127.0.0.1:8787` | **46 page/width combos**, 0 axe violations, 0 horizontal overflow |
| Dependency audit | `npm audit --omit=dev --audit-level=high` | **0 vulnerabilities** |

Axe/overflow report: `build/a11y/report.json`.

## Implemented

- Alembic dependency, `alembic.ini`, `migrations/env.py`, and two versioned revisions:
  - `0001_legacy_baseline`: idempotent legacy DDL; data-preserving no-op downgrade.
  - `0002_p06_ownership_and_entities`: ownership columns on `tasks`/`checkpoints`, default
    backfill, 22 target entity tables, tenant indexes, and reversible downgrade.
- CLI: `ops db upgrade|downgrade|current|backup|integrity-check|restore`.
- Runtime ownership: tasks and checkpoints persist `organization_id`, `workspace_id`, `user_id`;
  legacy tables are upgraded defensively so unmigrated stores keep working. Agent runs propagate
  the signed-in user/workspace into checkpoints.
- `/api/v1` typed read façade: auth/status, auth/session, settings, workspaces, projects,
  conversations, messages, runs, checkpoints, memory, approvals, providers, models,
  routing-decisions, usage, audit. Cursor pagination (`limit`/`cursor`), explicit sorts, filters,
  and problem+json errors are covered by tests. Cross-workspace filters return `403`.
- Failures from delegated legacy handlers are translated to the façade error shape; legacy
  `/v1/ops/*` behavior is unchanged.

## Verified invariants

- `upgrade head → downgrade base → upgrade head` on a clean SQLite database preserves legacy
  task rows and removes all P06-only tables/columns on downgrade.
- Task rows carry the signed-in user's `user_id` and `workspace_id`.
- Checkpoint reads filtered by workspace return only matching rows.
- `/api/v1/runs`, `/api/v1/projects`, `/api/v1/conversations`, `/api/v1/memory`, and
  `/api/v1/audit` are workspace-scoped; unauthenticated access returns `401`.
- Workspace file roots/tree/read/write/search, studio settings/actions, gate and consent snapshots,
  reports/analytics/export, savings, status, SSE events, dashboard decisions, memory, routing
  decisions, and agent resume are scoped by workspace.
- Configured SQLite DB (`.ops/ops.db`) was backed up, migrated to
  `0002_p06_ownership_and_entities`, copied, integrity-checked, restored, and verified without
  changing the live database.

## P06.1 closure pass (2026-12-18)

- Configured real SQLite DB (`.ops/ops.db`) was backed up and migrated to `0002_p06_ownership_and_entities`; `alembic_version` and P06 target tables verified present.
- `ops db` now supports `backup`, auto-backup before upgrade/downgrade (SQLite), `OPS_DATABASE_URL` override, `--yes` guard for `downgrade base`, `integrity-check`, `restore`, and verbose `current`.
- Legacy read isolation hardened for tasks/checkpoints/memory/agent events and upload/file-session list/get/delete (workspace-scoped; cross-workspace regressions added). `/api/v1` handled errors now return problem+json.
- Auth member list now requires admin role.

## P06.2 final closure pass (2026-12-18)

- Workspace isolation completed for file roots/tree/read/write/search, studio settings/actions,
  paid-consent/gate views, reports/analytics/export, savings/status, SSE/dashboard events,
  memory, routing decisions, chat verification, and agent resume; regressions added in
  `test_p05_auth_roles.py` and `test_p06_data_api.py`.
- Auth hardening closed locally: PBKDF2 rehash-on-login, stricter email validation, uniform
  known/unknown lockout behavior with dummy hash work, admin-only member list, default
  `local_token_delivery=false`, and secure cookies forced for non-loopback binds.
- SQLite backup/integrity-check/restore drill verified through the CLI and tests; DB sidecar and
  migration round-trip regressions pass.
- Dependency remediation verified: DOMPurify override `3.5.1`; production web audit reports zero
  vulnerabilities.
- Test cleanup removed duplicate P06 tests/helpers and stale sidecar fixture; full suite and all
  static gates pass.

## Known limits (not claimed as complete)

- **PostgreSQL unsupported/unverified** by policy (ADR-016): no driver/runtime/CI proof; `alembic upgrade head` with PostgreSQL URL failed (`psycopg` missing). SQLite is the only verified supported runtime.
- This is local code/test verification, not a penetration test, external security certification, or an exhaustive formal IDOR audit.
- Email verification is recorded (`email_verified`) but is not currently enforced as a login prerequisite in the local-account policy.
- The façade is read-only in P06. Mutations continue through `/v1/ops/*`; no `Idempotency-Key` write path.
- Physical `runs`/`conversations`/`messages` tables exist, but façade still maps legacy `tasks`.
- Provider/model/usage resources reflect local config/quota state only.
- No live provider smoke, no commit/tag/push/deploy, and no multi-tenant SaaS claim.

## Next

Acknowledge this gate, then start **P07 in the existing roadmap / P09 in the latest prompt: provider gateway and model registry**.
