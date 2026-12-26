# Remaining work — dependency-aware execution plan

## Rule

Do not start a stage until its dependencies and exit checks are recorded. Work in bounded tasks; no commit, tag, push, or deploy without explicit approval.

## Current sequence

1. **Audit** — done; refreshed 2026-12-17 after P06: `CURRENT_STATE_AUDIT.md`, `FEATURE_COMPLETION_MATRIX.md`, `SECURITY_GAP_ANALYSIS.md`, `TECHNICAL_DEBT.md`.
2. **P04 completion** — done locally; gate passed in `P04_P05_GATE.md`.
3. **P05 verification/fixes** — done locally; critical defects closed with regression tests; gate passed in `P04_P05_GATE.md`.
4. **P06** — done locally and **ACCEPTED** (2026-12-18): Alembic migrations, ownership columns, 22 target entity tables, `ops db` backup/integrity/restore, typed `/api/v1` read façade; evidence in `P06_GATE.md`.
5. **P06.1/P06.2 closure** — done locally: workspace-scope ownership across legacy APIs/studio/SSE/resume, auth hardening, SQLite backup/restore drill, dependency audit, final docs/verification (317 Python tests, 16 P06 tests).
6. **P07** — **ACCEPTED locally 2026-12-18** (`P07_GATE.md`, latest prompt P09): provider capability contract tests, model registry, health/SSRF-safe calls, and config-check/live-probe separation verified with mock/fixture transports. Live external smoke with user-provided credentials remains pending and is not claimed.
7. **P08** — **ACCEPTED locally 2026-12-18** (`P08_GATE.md`, latest prompt P10): bounded retry/backoff with `Retry-After`, per-model circuit breaker, explain records with attempts/retries, measured Router Lab compare/log endpoints, React `/quota` + `/router`, classic Studio Router Lab updates, and paid/private invariants verified with mock transports. Live external comparisons remain credential-dependent and unclaimed.
8. **P09** — **ACCEPTED locally 2026-12-18** (`P09_GATE.md`, latest prompt P11): agent approval/recoverability hardening.
9. **P10** — **gate passed locally 2026-12-19** (`P10_GATE.md`): guarded workspace files/search/terminal, Monaco workspace tab, Git status/diff/stage/commit, clone/branch import, approval-gated destructive Git operations, and conflict-checked rollback with audit. Acceptance pending explicit review.
10. **P11** — **ACCEPTED locally 2026-12-19** (`P11_GATE.md`): per-user/workspace/project memory isolation and deletion, trust labels/policy rejection/redaction/retention, ignore-aware scoped FTS5 index with migration and opt-in deterministic local embeddings, poisoning tests, React `/memory`, and classic Studio Memory view.
11. **P12** — **ACCEPTED locally 2026-12-19** (`P12_GATE.md`): persisted SDLC workflow boards with tasks/citations/approval gates and planning-only release-readiness checks; React `/workflows`, classic Studio Workflows view, workflow APIs/tests, and a startup CLI/package recovery fix.
12. **P13** — **VERIFIED LOCALLY 2026-12-19** (`P13_GATE.md`): OWASP LLM assessment and regression suite, workflow restart-persistence proof, CDP browser smoke, Playwright system-Chrome smoke, real Redis multi-instance proof, coverage gate (84.66%, threshold 80%), CI jobs, and credential-gated provider smoke harness. Unverified external blockers: real provider credentials, GitHub Actions execution, OS sandbox/pentest, staging/deploy/rollback, native desktop packaging.
13. **React route completion** — **implemented locally 2026-12-20**: `/models`, `/planner`, `/insights`, `/extensions`, and `/projects` backed by shared contracts/SDK and gateway APIs, with honest estimate/unverified labels, provider-embedding controls in `/memory`, Playwright coverage, and authenticated a11y (58 combos). `ComingSoonPage.tsx` was removed during the 2026-12-20 cleanup pass. React `/settings` now also includes server settings controls and account export download, and `/mission` includes a persisted task board. Full classic Studio account/settings parity remains incremental.
14. **Provider-backed embeddings + PostgreSQL migration smoke** — **implemented locally 2026-12-20**: provider embedding build/search wired into memory index/search with mock-provider/validation tests; `scripts/check_postgres.py` and CI `postgres` job run upgrade/downgrade/upgrade smoke on `postgres:16-alpine` (migration smoke only; runtime unsupported).
15. **Account export, React server settings, Mission task board** — **implemented locally 2026-12-20**: `GET /v1/ops/account/export` (session-gated, workspace-scoped, secret-redacting), contracts/SDK `exportAccount`, React Settings download and server settings form, Mission persisted task board loading tasks into the run form, non-default workspace project-root isolation fix, `tests/unit/test_account_export.py`, web tests (45), lifecycle `15_account_export` (25/25 total).
16. **P14** — PostgreSQL runtime, scheduled backup/DR drill, platform packages, release candidate; no unverified release/tag.
17. **Final completion pass (2026-12-20)** — **implemented locally**: React `/models` provider key save/remove for admins/owners with CSRF and no key echo; stale scaffold copy removed from Home/Session/Onboarding; generated caches/build cache cleaned (`.ops` data, report evidence, and `dist/` package preserved); final `README.md` and `docs/final_conclusion.md` written; all local gates re-verified (web 45 tests / 11 files, coverage 68.49/57.78/67.15/68.45; Python 416/1 skipped, 84.99%; a11y 58 combos; CDP 12 steps; Playwright 1; auth 15/15; lifecycle 25/25; source package + `SHA256SUMS` OK). External blockers remain unchanged.

## P04 bounded task (this checkpoint)

- Add route-driven breadcrumbs with `aria-label="Breadcrumb"` and document title.
- Add notification/toast provider with real actions (save, copy URL, query errors, sign-out result) and an `aria-live` region; no fake bell data.
- Add user menu driven by auth state: account link, classic link, sign out with CSRF warm-up; close on Escape/outside click.
- Add resizable/collapsible shell rail and editor height using persisted local layout state; keyboard-accessible handles.
- Fix palette default ordering, add explicit input label, platform-aware shortcut label.
- Fix tab keyboard behavior and field error association.
- Add component/layout tests and expand a11y runner to all routes plus mobile drawer.
- Reconcile Home/Settings and route-parity docs.

## P05 bounded task (this checkpoint)

- Remove unauthenticated reset-token exposure; keep local token delivery only for authenticated verification and explicitly documented local recovery workflow.
- Fix `onboarding_get` session assignment.
- Add role checks to workspace write/search.
- Namespace studio controls by workspace/user.
- Invalidate outstanding reset tokens on issue and successful reset; make consume+reset atomic or documented safe.
- Add deletion audit record without deleting the audit trail.
- Add regression tests for each fix; rerun all auth suites.

## Later-stage dependencies

| Feature | Depends on | Why |
|---|---|---|
| Projects/repositories UI | P06 migrations + workspace ownership | Needs stable entities and authorization |
| Provider model registry | P07 adapters + user credentials | Must not fabricate availability |
| Benchmark dashboard | P08 measured evaluation records | Must distinguish measured/published/estimated |
| Approval dialog | P09 persisted approval records | Needs real state machine event source |
| Terminal/Git UI | P10 verified execution boundary | Restricted cwd is not a secure sandbox |
| Memory deletion UI | P11 project-scoped stores | Implemented with isolation/deletion tests |
| Mission board | P12 persisted tasks | Avoid fake progress |
| Release | P13 gates + P14 platform verification | No unverified release |

## Current checkpoint

P04/P05, P06, P07, P08, P09, P10, P11, and P12 gates are documented in `P04_P05_GATE.md`, `P06_GATE.md`, `P07_GATE.md`, `P08_GATE.md`, `P09_GATE.md`, `P10_GATE.md`, `P11_GATE.md`, and `P12_GATE.md`; P06–P09 were accepted locally 2026-12-18, P11/P12 accepted locally 2026-12-19, and P10 gate passed locally 2026-12-19 pending explicit review. P13 is verified locally (`P13_GATE.md`) with external blockers listed; see `docs/architecture/current-state.md` and `CLEANUP_PLAN.md`. Latest verification (2026-12-21, after Phase 5 optimizer stabilization): 448 Python tests passed / 1 skipped, 84.18% coverage, ruff/format (491 files) and mypy (158 files) pass, 59 web tests (12 files, 66.69/56.06/64.76/66.99 coverage), Alembic head `0003_optimizer_evaluations` (migration tests pass; local `.ops/ops.db` upgraded with data preserved), 21 optimizer tests; prior local evidence retained: 31 Studio tests, 6 VS Code tests, 1 Playwright system-Chrome smoke passed, 82 authenticated a11y combinations with 0 violations/overflow, docs site 34 pages, CDP smoke 12 steps, PostgreSQL migration smoke passed on ephemeral `postgres:16-alpine` at `0002` (not rerun for `0003`), Redis multi-instance check `ok:true` (prior pass), live isolated auth/account journey 15/15, full isolated lifecycle 25/25 (`scripts/live_lifecycle_acceptance.py`), and Linux source package + `SHA256SUMS` verified after rebuild. Startup repairs (root `npm run dev`, actionable missing-config error, `ops restart`, unmanaged-gateway detection) have regression tests; unused `ComingSoonPage.tsx` removed. Live external provider smoke, live provider embedding quality, GitHub Actions execution, staging/deploy/rollback, OS sandbox/pentest, and native desktop packaging remain unverified and are not claimed.
