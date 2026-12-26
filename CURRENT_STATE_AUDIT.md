# Current state audit — OPS Studio

- **Date:** 2026-12-21 (refreshed after Phase 5 optimizer stabilization and Alembic revision `0003_optimizer_evaluations`)
- **Scope:** audit before the next phase gate; generated bundles, `node_modules`, and `.venv` excluded from detailed reading.
- **Classification legend:** `IMPLEMENTED_AND_VERIFIED` — working and checked with tests/runtime evidence; `IMPLEMENTED_BUT_UNVERIFIED` — code present but not fully exercised here; `PARTIALLY_IMPLEMENTED` — some path works, declared scope does not; `NOT_IMPLEMENTED` — no working code found; `BLOCKED` — cannot be verified here without host/credentials/approval.

## Verification rerun

Latest local verification on 2026-12-21 (Phase 5 stabilization): **448 Python tests passed, 1 skipped** with **84.18%** coverage (threshold 80%) under `-W error::ResourceWarning`, ruff check/format (491 files) and mypy (158 files) passed, **59 web tests** passed in 12 files with 66.69/56.06/64.76/66.99 coverage, web typecheck/lint/build passed, Alembic head `0003_optimizer_evaluations` (idempotent add, data-preserving no-op downgrade) with 3 migration tests and 21 optimizer tests; the local `.ops/ops.db` was upgraded to `0003` with data preserved. Prior local evidence retained: 31 legacy Studio tests, 6 VS Code tests, docs site 34 pages, a11y 82 authenticated combinations with 0 violations and 0 overflow, CDP smoke 12 steps, Playwright system-Chrome smoke passed including `/models`, `/planner`, `/insights`, `/extensions`, and `/projects`, `npm audit --audit-level=high` and `npm audit --omit=dev --audit-level=high` both reported 0 vulnerabilities, PostgreSQL migration smoke passed on ephemeral `postgres:16-alpine` at `0002` (not rerun for `0003`), Linux source package + `SHA256SUMS` verified after rebuild, live isolated auth/account journey 15/15, and full isolated lifecycle 25/25 (`scripts/live_lifecycle_acceptance.py`, including `15_account_export`). Earlier increments added workspace-scoped account data export, React server settings, persisted Mission task board, and workspace project-root isolation. Startup repairs (root `npm run dev`, actionable missing-config error, `ops restart`, unmanaged-gateway detection) are covered by tests; unused `ComingSoonPage.tsx` was removed and `apps/web/coverage/` is gitignored. Root `package.json` has no `build` script; the correct web build command is `npm run build:web`.

## Phase-label reconciliation

The latest prompt renumbers phases. Existing gate files use the original roadmap labels; those gate files remain the evidence of record. Do not redo completed work solely because of the renumbering.

| Latest prompt label | Existing label | Current mapping |
|---|---|---|
| P06 audit/acceptance | audit gate | This audit and `P06_GATE.md` verification |
| P07 design system/shell | P04 | Passed in `P04_P05_GATE.md` |
| P08 auth/roles | P05 | Passed in `P04_P05_GATE.md` |
| P09 providers/model registry | P07 | Accepted locally 2026-12-18 (`P07_GATE.md`) |
| P10 router/quota | P08 | Accepted locally 2026-12-18 (`P08_GATE.md`); bounded resilience, explain attempts/retries, measured Router Lab APIs with classic + React UI |
| P11 coding-agent | P09 | Implemented locally with persistent approvals/checkpoints; full live-agent browser matrix not run |
| P12 orchestration | P09/P10/P12 | Accepted locally 2026-12-19 (`P12_ACCEPTANCE_REPORT.md`): workflow boards/tasks/citations/approval gates, planning-only readiness, React/Studio parity |
| P13 memory/index | P11 | Accepted locally 2026-12-19 (`P11_ACCEPTANCE_REPORT.md`): scoped memory/index APIs, poisoning tests, React/Studio parity |
| P14 benchmark/eval | P08/P13 | Synthetic/replay evidence only; no live measured history |
| P15 deployment | P14 | Prepared; platform packaging, Postgres, and release still blocked |

## Repository facts

- Hybrid application: classic vanilla Studio at `/app`, React app at `/next`; ADR-0002 keeps both during parity work.
- Backend is FastAPI with raw `sqlite3` per domain (`.ops/ops.db`, `.ops/auth.db`, `.ops/data_hub.db`, `.ops/index.sqlite`). Alembic 1.20.1 is installed for versioned schema migrations; there is no Postgres runtime.
- Working tree is large and dirty; branch `master` has no commits. No commit, tag, push, publish, or deploy was created.
- Auth uses PBKDF2-HMAC-SHA256, hashed tokens, CSRF on mutations, role ranking, owner protection, and workspace-scoped controls.
- `/api/v1` is a typed read façade over existing services; mutations still go through `/v1/ops/*`.

## Stage status (existing roadmap labels)

| Stage | Status | Evidence / reason |
|---|---|---|
| P01–P03 | IMPLEMENTED_AND_VERIFIED | Product/architecture docs, ADRs, monorepo scaffold, scripts, CI, and docs site exist. |
| P04 | IMPLEMENTED_AND_VERIFIED | Shell, breadcrumbs, notifications, user menu, resizable panels, palette, Monaco, and a11y checks passed in `P04_P05_GATE.md`. |
| P05 | IMPLEMENTED_AND_VERIFIED | Auth/roles/workspace isolation critical defects closed with regression tests in `P04_P05_GATE.md`. |
| P06 | IMPLEMENTED_AND_VERIFIED locally | Alembic migrations, ownership columns, 22 target entity tables, `ops db`, typed `/api/v1` read façade, workspace isolation closure, auth hardening, and SQLite backup/restore drill verified in `P06_GATE.md`; **ACCEPTED locally 2026-12-18**. |
| P07 | IMPLEMENTED_AND_VERIFIED locally | Provider adapters, capability contract, SSRF-safe configuration, redaction, config-check/live-probe separation verified in `P07_GATE.md`; **ACCEPTED locally 2026-12-18**. Live external smoke remains pending. |
| P08 | IMPLEMENTED_AND_VERIFIED locally | Router/quota/forecast, explain records, bounded retry/backoff/circuits, measured Router Lab API + classic/React pages, and paid/private invariants verified in `P08_GATE.md`; **ACCEPTED locally 2026-12-18**. Live external comparisons remain pending. |
| P09 | IMPLEMENTED_AND_VERIFIED | Persistent approval records, `AWAITING_APPROVAL`, staged apply on approval, reject/drift blocking, task id on runs/checkpoints, gateway approval endpoints, React `/mission` approval inbox, and contracts/SDK approval types; see `P09_GATE.md`. |
| P10 | IMPLEMENTED_AND_VERIFIED locally | Guarded workspace API, Monaco workspace tab, allow-listed terminal, Git status/diff/stage/commit, clone/branch import, approval-gated destructive Git operations, and conflict-checked rollback with audit; gate passed locally 2026-12-19 (`P10_GATE.md`), acceptance pending review. Runtime is not a sandbox. |
| P11 | IMPLEMENTED_AND_VERIFIED locally, ACCEPTED | Per-user/workspace/project memory store and APIs, session memory list/delete, ignore-aware scoped FTS5 index, poisoning/evidence-not-policy tests, React `/memory`, classic Studio Memory view; `P11_ACCEPTANCE_REPORT.md`. |
| P12 | IMPLEMENTED_AND_VERIFIED locally, ACCEPTED | Persisted workflow store/API with tasks, citations, approval gates, planning-only release-readiness, React/Studio parity, local tests and CDP/Playwright evidence; `P12_ACCEPTANCE_REPORT.md`. |
| P13 | VERIFIED LOCALLY | Security/contract regressions, CDP + Playwright smoke, coverage gates, real Redis multi-instance enforcement, bounded CPU/RSS sample, credential-gated provider harness, CI jobs configured; external pentest/sandbox/staging remain unverified. |
| P14 | PARTIALLY_IMPLEMENTED / BLOCKED | Docs/systemd/Tauri/VS Code/release workflows exist; no tag/artifacts, native build blocked by GTK/WebKit host libs, staging deploy unverified, Postgres runtime unsupported. |

## Confirmed working areas

- Auth basics: PBKDF2-HMAC-SHA256 with random salt, hashed session/auth tokens, CSRF, lockout, session expiry/revocation, role ranking, owner protection.
- Workspace scoping: members, settings, onboarding, audit, studio controls/actions, paid consent,
  file roots/edit/search, reports/analytics, SSE, memory, routing decisions, and agent resume are
  scoped by workspace.
- Classic Studio: auth, onboarding, dashboard, session inspector, memory inspection/deletion, quota/map/models/router/planner/insights/extensions/settings, SSE, guarded file editor, PWA assets.
- React shell: grouped navigation, mobile drawer, skip link, breadcrumbs, notifications, user menu, command palette, resizable persisted rail/editor, lazy Monaco, responsive overflow checks. `/quota`, `/router`, `/models`, `/mission`, `/planner`, `/session` workspace tools, `/memory`, `/insights`, `/extensions`, and `/workflows` are functional; all documented routes are service-backed and the unused `ComingSoonPage.tsx` was removed.
- Backend: mock provider, OpenAI-compatible adapter, router/quota/forecast/planner/cost/privacy gates, task APIs, agent orchestration, checkpoints, verifier allow-list.
- Data/API: Alembic upgrade/downgrade round trip on SQLite, ownership propagation for tasks/checkpoints, 22 target entity tables, `ops db` CLI, typed `/api/v1` read façade with pagination/filter/sort/problem+json, and workspace-scoped reads.
- Tooling: pytest, ruff/mypy, web typecheck/lint/vitest, Vite production build, axe/CDP a11y runner, docs site builder.

## Defects closed since the 2026-12-05 audit

1. `POST /v1/ops/auth/recover` no longer returns reset tokens; local recovery uses `ops auth reset --email <email>`.
2. `onboarding_get` no longer dereferences an unresolved session.
3. Workspace write/search routes require `developer`; reads remain session-gated.
4. Remote auth is no longer inferred from bind host; non-loopback/proxied requests require configured password.
5. Studio controls, actions, and paid consent are workspace-scoped.
6. Account deletion writes a durable `deletion_events` record and preserves it.
7. Reset tokens are revoked on issue/use; password change revokes auth tokens.
8. `_require_role` fails closed when auth is enabled and no session exists.
9. Workspace file roots/tree/read/write/search and studio reports/analytics/settings/actions/SSE
   plus memory/routing-decision/status/savings reads are workspace-scoped.
10. Agent resume checkpoint lookup is workspace-scoped; CLI agent-run keys are typed.
11. Auth hardening closed locally: member list admin-only, uniform known/unknown lockout behavior,
    PBKDF2 rehash-on-login, stricter email validation, `local_token_delivery=false` default, and
    forced `Secure` cookies for non-loopback binds.
12. SQLite backup/integrity/restore CLI drill and WAL/SHM sidecar handling verified; P06 duplicate
    tests/fixtures cleaned.

## Outstanding gaps and dependencies

- P06, P07, and P08 are accepted locally as of 2026-12-18; provider and router gates are verified.
  Agent approval/recoverability hardening remains the next stage and needs explicit acknowledgment.
- PostgreSQL migration execution and Postgres runtime are unverified; only SQLite was exercised.
- `/api/v1` has read resources plus bounded run-creation and approval-decision mutations with `Idempotency-Key` replay/conflict handling; full repository cutover and remaining façade mutations are pending.
- Physical `runs`/`conversations`/`messages` tables exist, but the façade still maps legacy `tasks`; no duplicate write path was introduced.
- Provider/model/usage resources reflect local config/quota state; credential-gated `scripts/live_provider_smoke.py` exists but no real-provider smoke ran because credentials were not supplied.
- All documented React routes are now service-backed (2026-12-20); React `/settings` includes server mode/cap/private-pattern/telemetry controls and workspace-scoped account export download, and `/mission` includes a persisted task board. Classic Studio remains the fallback and full account/settings/visual parity is not claimed. The unused `ComingSoonPage.tsx` placeholder was removed during the 2026-12-20 cleanup pass. Provider-backed embedding quality remains unverified.
- Execution isolation is not proven; allow-listed command execution is not a secure sandbox. GitHub Actions was not executed; production Redis HA/TLS/LB/multi-host soak is not verified.
- Desktop native packaging is blocked on GTK/WebKit/GObject libs; Windows/macOS runners and signing are unavailable here.
- Release requires explicit approval, green gates, clean-tree/commit decision, version alignment, artifacts, and checksums.
- Medium-severity findings from the 2026-12-05 security review were closed locally during P06.2;
  this is still not a penetration test, external security certification, or exhaustive formal
  IDOR audit. Residual limits are in `P06_GATE.md`.

## Overall assessment

The repository is a substantial beta implementation with local QA closure, not a production release. P04–P09 are locally verified with gate evidence and accepted locally; P11 and P12 are accepted locally on 2026-12-19; P13 QA/integration is verified locally with CDP/Playwright browser smoke, coverage thresholds, real Redis multi-instance enforcement, and bounded performance evidence. External prerequisites remain live provider credentials, GitHub Actions execution, OS sandbox proof, independent pentest, staging deploy/rollback, and explicit release approval. No commit, tag, push, publish, or deploy was performed.
