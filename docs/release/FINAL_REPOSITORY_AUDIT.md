# Final Repository Audit

> **Historical snapshot (2026-12-19, Phase A).** Superseded by `docs/architecture/current-state.md`, `CLEANUP_PLAN.md`, and `P13_GATE.md` for current verified evidence.

Date: 2026-12-19 (local workspace audit)  
Scope: existing OPS repository at `/home/cherry/Ops/ops` (Phase A only). No deploy, commit, tag, push, DB reset, or destructive operation performed.

## 1. Audit method / evidence basis

- Inspected code/docs/config directly (read-only audit except this report file).
- Evidence sources: source files under `src/ops/`, `apps/web/src/`, `web/studio/`, `packages/`, `extensions/vscode/`, `desktop/`, `tests/`, `scripts/`, `.github/workflows/`, `deployment/`, `docs/`, and gate/status docs.
- Commands executed for baseline confirmation only: `pwd`, `git rev-parse --show-toplevel`, `git status --short`, directory listings.
- Not executed in this phase: full test suites, load tests, live provider calls, PostgreSQL runtime checks, penetration tests. Claims below are separated into **verified by code/docs** vs **not verified / blocked**.

## 2. Repository/worktree state (preserve)

- Canonical repo root / working directory: `/home/cherry/Ops/ops` (`master`, no configured remote shown by `git remote -v`).
- Worktree is dirty before this audit (`git status --short` showed 346 changed/untracked entries at audit start). Existing user/untracked work MUST be preserved.
- This session also made minimal, reversible P13 hardening changes (not committed): `apps/web/src/App.tsx` (React `RequireAuth` redirect for protected routes), `apps/web/src/pages/WorkflowsPage.tsx` + `MemoryPage.tsx` (test IDs), related web test adjustments, `scripts/e2e_smoke.mjs` (real React form flow + logout redirect assertion), `apps/web/vitest.config.ts` (coverage thresholds), and `P13_GATE.md` coverage note update. These were locally verified earlier in session (`web typecheck/test/build`, `pytest 371 passed`, `ruff/format/mypy`, studio/vscode tests, docs build, e2e smoke, a11y, npm audit) but are not acceptance/release evidence.

## 3. Architecture / entry points

| Area | Entry points / key files | Notes |
|---|---|---|
| FastAPI gateway | `src/ops/gateway/app.py` (`create_app`, mounts routers/static), `src/ops/gateway/state.py` (`GatewayState/build_state`) | Central runtime composition; mounts `/app` (classic Studio) and `/next` (React dist) when present. |
| API routers | `src/ops/gateway/routes.py` (legacy `/v1/*` + ops endpoints), `api_v1.py` (`/api/v1` read façade), `studio.py` (auth/onboarding/settings/approvals/studio endpoints), `workspace_routes.py`, `memory_routes.py`, `workflow_routes.py` | Mixed legacy + typed read façade + feature routers. |
| CLI | `pyproject.toml` (`ops = ops.cli.main:main`), `src/ops/cli/main.py` | Large argparse CLI: serve/start/stop/logs, db, keys, smoke, doctor, agent, memory/checkpoint/plan/forecast etc. |
| React web | `apps/web/src/main.tsx`, `App.tsx`, `lib/api.ts`; built to `apps/web/dist` served at `/next` | SPA with React Router basename `/next`. |
| Classic Studio | `web/studio/index.html`, `app.js`, `api.js`, `views.js`, `styles.css`; served at `/app` | Legacy/stable local-first SPA, parallel to React. |
| Shared packages | `packages/contracts/src/index.ts`, `packages/sdk/src/index.ts`, `packages/shared/src/*` | Shared route/API contracts, typed client, shared theme/layout helpers. |
| VS Code extension | `extensions/vscode/package.json`, `src/extension.ts`, `src/gateway.ts` | Loopback gateway integration; status/decisions/plan/sign-in/start-stop/doctor commands. |
| Desktop | `desktop/` (Tauri v2: `package.json`, `src-tauri/tauri.conf.json`, `src-tauri/src/lib.rs`, `ui/*`) | Desktop shell manages local gateway; no `apps/desktop` dir. |
| Docs/build | `scripts/build_docs_site.py`, `docs/`, `build/docs-site` | Docs builder present; docs deployment workflow exists. |

## 4. Security / auth / request controls (code-verified)

### 4.1 App middleware & controls (`src/ops/gateway/app.py`, `security.py`)
- Middleware present: body-size limit (`MAX_BODY_BYTES=2MB`; upload paths use larger archive-derived limit), security headers + CSP for `/app` and `/next`, origin/host guard, remote Basic auth guard.
- Origin guard exempts only `/healthz` and `/health`; uses host/origin/port compatibility checks (`request_origin_error`) but does not compare scheme.
- Remote auth: non-loopback/proxied requests require `server.password`; if password configured it is also enforced. `/healthz` exempt. Failed basic-auth attempts are in-memory locked out after 10/60s (returns 429). This is process-local, not distributed.
- Body limit checks `Content-Length` only; chunked transfer bodies are not equivalently capped by this middleware.

### 4.2 Auth system (`src/ops/auth/service.py`, `src/ops/gateway/studio.py`, `src/ops/config.py`)
- Local accounts/sessions in auth SQLite store. Passwords: PBKDF2-HMAC-SHA256 (default 600k iterations, 16-byte salt), `compare_digest`.
- Login lockout: 5 failures / 900s window / 900s lockout (configurable in `AuthConfig`); dummy hash on invalid user path.
- Sessions: random token (`token_urlsafe(32)`), SHA-256 token hash stored; CSRF token (`token_urlsafe(24)`) stored per session; logout revokes session.
- Signup/login/logout/session/verify/request+confirm/recover/reset/invite/members/role/audit/delete-account endpoints exist in studio router.
- CSRF required for mutating auth-protected studio operations via `_require_csrf` (`x-ops-csrf`); cookie auth uses HttpOnly cookie (`ops_session` default), `SameSite=Lax`, `Secure` when configured/non-loopback.
- Roles: viewer/developer/admin/owner; `_require_role` enforced on selected endpoints; first user becomes owner.
- Email verification tokens exist but are not a login prerequisite (code-verified).
- `auth.secure_cookies` defaults false (must be enabled/manual for loopback HTTPS proxy).

### 4.3 Auth enforcement gaps / inconsistencies
- `/v1/chat/completions` does **not** call `_guard`; it resolves session optionally. Intended local OpenAI-compat behavior, but after first user setup chat/provider-spend endpoint is not locally session-authenticated like other mutating ops flows (security/product decision risk).
- `_guard` in legacy routes skips auth when auth disabled or no users exist. This is by design for local-first bootstrap but means pre-first-user local state is exposed on loopback.
- Frontend now has a React route guard redirect (this session), but backend remains the source of truth; not every read endpoint requires CSRF (expected for GET), and protection is route-specific.
- No global inbound request rate limiter for API endpoints/workflow/memory/auth HTTP routes (see Phase C gap).

## 5. Workspace / user isolation

- Auth/workspace scoping helpers exist (`_session`, `_scope`, `_workspace`, role checks) in gateway routes (`studio.py`, `workspace_routes.py`, `memory_routes.py`, `workflow_routes.py`).
- Workflow/memory/workspace routes use workspace/user scoping (`workspace_id`/session context) and `OpenAIHTTPError` mapping; P12/P13 tests/gates report cross-workspace 404 isolation and auth+CSRF negative tests (docs/pytest evidence; not rerun in this phase).
- Workspace file access uses `ops.agents.workspace` path normalization/validation (`..`, absolute, null bytes, `~`, secret/binary restrictions, size caps).
- Terminal execution (`ops.verifier.runner`) is allow-listed (`python/pytest/ruff/npm/node/go/cargo` default), `shell=False`, rejects shell metacharacters, validates path args, bounded timeout/output/env. **Not a sandbox / OS isolation proof.**
- Git destructive/remote operations require approval token workflow in `workspace_routes.py` (single-use/operation-root-arg match checks code-verified).

## 6. Data / DB / migrations / backup

- Primary runtime storage is SQLite under `.ops/` by default (`config.storage.*` in `src/ops/config.py`), including `ops.db`, `auth.db`, memory/index/hub/checkpoint/task/event stores etc.
- Alembic present (`alembic.ini`, `migrations/env.py`, `migrations/versions/0001_legacy_baseline.py`, `0002_p06_ownership_and_entities.py`, `0003_optimizer_evaluations.py`). `migrations/env.py` uses `OPS_DATABASE_URL` or config attribute; `target_metadata = MetaData()` (manual revisions, no autogenerate metadata).
- Current state (2026-12-21 stabilization): DB at revision `0003_optimizer_evaluations` locally; SQLite-only runtime verified. The earlier P12/P13 snapshots were at `0002_p06_ownership_and_entities`.
- CLI includes `ops db backup`, `integrity-check`, `restore --yes` (non-SQLite refused), `upgrade` with auto backup unless `--no-backup` (code in `src/ops/cli/main.py` per audit; command behavior not rerun now).
- Backups exist: `.ops/ops.db.bak-20261218T0202*` (do not delete). P13 reported temp-copy backup/restore/integrity pass.
- PostgreSQL: compose/config references exist (`infra/compose/postgres.yml`, `scripts/check_postgres.py`, config supports URL), but runtime/migrations unverified and `psycopg` unavailable in current environment (gate/docs). No PostgreSQL restore implementation/scheduled backup evidence.

## 7. Workflow / memory / provider / model / eval

- Workflows: persistent store/routes/UI present (`src/ops/workflows/store.py`, `release.py`, `gateway/workflow_routes.py`, React `WorkflowsPage`, classic Studio workflows view, contracts/SDK methods). P12 gate passed locally pending acceptance; release readiness is planning/config-check only (`deployment_executed:false`, no publish/tag/push/deploy).
- Memory: project memory + session memory + scoped local index present (`memory_routes.py`, `ops.memory.project`, `ops.index.*`, React `MemoryPage`, classic Studio memory). P11 gate passed locally pending acceptance. Embeddings path is deterministic local hash implementation; provider-backed embedding quality unverified.
- Providers/model routing: provider registry/adapters exist (`ops.providers.*`, router/quota/eval modules). Mock provider supported; live provider smoke/comparison requires real credentials and is unverified. No silent cloud escalation claims should be made without config/consent evidence.
- Evals: `src/ops/eval/run.py`/suite support mock/local smoke-router evaluation (code/docs). Live multi-provider evidence missing.

## 8. Frontend / clients / tests / CI (code/docs-verified)

- React: real pages for home/onboarding/mission/session/quota/router/memory/workflows/settings; placeholder `ComingSoonPage` for models/planner/insights/extensions. Shared SDK handles CSRF/session cookie requests.
- Classic Studio: full separate SPA at `/app` with broad route set; remains stable/parallel surface.
- VS Code extension: real loopback command/status integration; tests exist. Desktop: Tauri shell in `desktop/` (source + packaging path), host build deps may block native build.
- Python tests: pytest configured (`tests/`, `-q`, asyncio auto); coverage threshold enforced via documented `--cov-fail-under=80` command. Latest local run: 448 passed / 1 skipped, 84.18% coverage; 59 web tests / 12 files; Alembic head `0003_optimizer_evaluations`.
- Web tests: Vitest + Testing Library; 9 test files. Coverage thresholds now configured in `apps/web/vite.config.ts` (60/60/55/50) from this session; not yet CI-enforced command.
- E2E: custom CDP smoke script (`scripts/e2e_smoke.mjs`) with Chrome binary; not Playwright. Covers auth/onboarding negative CSRF+invalid payload, workflow CRUD/gate conflict/readiness, memory CRUD, React workflow/memory real form submits, logout/login and protected-route redirect.
- A11y: custom axe/CDP script (`scripts/a11y_check.mjs`), report 54 combos/0 violations in P13.
- CI (`.github/workflows/ci.yml`): checks (ruff/format/mypy/pytest/gitleaks), studio, web (typecheck/lint/test/build/a11y), e2e CDP smoke, vscode, package smoke. Missing/limited: no Playwright, no load/rate-limit/concurrency job, no PostgreSQL job, no CI pytest coverage gate, CI web uses `npm run test` (no `--coverage`), no DAST/pen-test/sandbox proof jobs.

## 9. Security concerns / technical debt / duplicates (factual)

### Security concerns
- No global inbound API rate limiting/throttling for expensive/authenticated routes (only basic-auth failure lockout in middleware + provider-side limits). Abuse/load protection evidence missing.
- `/v1/chat/completions` lacks local session auth guard while other ops routes are guarded after setup (design risk).
- In-memory basic-auth lockout is process-local only.
- Body-size enforcement relies on `Content-Length`.
- Terminal execution is bounded/allow-listed but not OS-sandboxed.
- Email verification exists but not required.
- No documented external penetration test / security certification; docs explicitly deny certification.
- Secrets handling appears careful in code (keychain/env/secret store, redaction), but no secret-leak audit beyond code inspection and prior scans.

### Technical debt / maintainability
- Dirty/large worktree and mixed maturity surfaces (React `/next` + classic `/app` + desktop + vscode + CLI) increase regression risk.
- API surface is mixed (`/v1/*`, `/v1/ops/*`, `/api/v1` read façade) with partial compatibility shims.
- Some status docs contain stale/contradictory counts (e.g., older test counts in CURRENT_STATE_AUDIT/REMAINING_WORK vs newer P12/P13 gates).
- Coverage not enforced in CI; P13 e2e is smoke-only.

### Duplicates / unnecessary complexity candidates (no deletion in audit)
- Parallel UI surfaces (`/app` and `/next`) are intentional but duplicate navigation/functionality; keep until parity/acceptance decision.
- Multiple status/gate docs overlap; needs consolidation without deleting historical evidence.
- `apps/desktop` absent but `desktop/` exists (naming mismatch only; not duplicate runtime).

## 10. Phase A gap summary (inputs for next phases)

- **Phase B:** confirm backend endpoint authz/CSRF/session-expiry/CORS/cookie behavior end-to-end; resolve/explicitly accept `/v1/chat/completions` auth posture.
- **Phase C:** audit/add rate limiting for auth, workflow, memory, expensive/provider endpoints; tests for limits/reset/concurrency/IP/user/anonymous/distributed behavior.
- **Phase D:** reproducible load/concurrency suite with bounded local runs and measured latency/error/resource metrics.
- **Phase E:** enforce backend/frontend/critical-module coverage gates in CI/config.
- **Phase F:** add Playwright E2E + CI integration; keep CDP smoke if useful.
- **Phase G/H:** map P11/P12/P13 original criteria to evidence; do not mark PASS without command/result evidence.
- **Phase I/J:** Postgres real runtime/backup-restore, live provider creds smoke, sandbox boundary proof, security validation, release/rollback/monitoring docs.

## 11. Safe recommendation (minimal next change)

Proceed to Phase B on a narrow scope: produce an auth/authorization matrix for protected routes (`studio`, workflow, memory, workspace, routes.py, api_v1, chat completions), then add missing backend tests for anonymous/expired/invalid/revoked/cross-user/CSRF-negative cases before any refactor. Do not weaken existing guards. 
