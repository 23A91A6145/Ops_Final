# Safe cleanup and architecture reconciliation plan

- **Date:** 2026-12-19
- **Status:** Phases B1 (documentation truth), B2 (evidence reconciliation, matrix at `docs/release/P11_P13_EVIDENCE_MATRIX.md`), and B3 (full local re-verification) completed 2026-12-19. C-06 (React route stubs), C-07 (Studio control persistence), and C-08 (SQLite lifecycle warnings) closed locally 2026-12-20; C-01 received bounded idempotent run/approval mutations. Remaining Phase B4 code/data debt requires scoped decisions; no destructive action is authorized by this document.
- **Baseline:** 356 changed/untracked entries on `master` at this audit pass (353 at Phase A start), no commits, no remote configured. Preserve all unknown or pre-existing work.
- **Backup:** `/home/cherry/ops-backups/ops-phase-a-20261219T171241.tar.gz` (created before Phase A changes; excludes `.git`, `.venv`, `node_modules`, `build`, `dist`).

## 1. Safety rules

1. **No deletion, rewrite, or mass rename** of existing source, tests, docs, data, or unknown files without explicit approval.
2. **Preserve user data:** never modify or remove `.ops/*.db`, `.ops/ops.db.bak-*`, uploads, logs, or workspace data; use copies/temporary directories for drills.
3. **Preserve historical evidence:** gate files, acceptance reports, and old audit documents are history; correct status in new/central docs or annotate superseded statements rather than deleting history.
4. **No release actions:** no commit, tag, push, publish, deploy, or paid-provider call unless explicitly requested and authorized.
5. **Test before and after:** every cleanup/code change must preserve passing tests; run targeted checks first, then the full local verification set.
6. **Document limits:** do not claim external validation, sandboxing, PostgreSQL runtime, or CI execution that has not happened.

## 2. Architecture audit findings

| ID | Finding | Evidence | Risk | Action | Verification |
|---|---|---|---|---|---|
| B-01 | Architecture docs described implemented React/contracts as “planned” | `docs/architecture/system-context.md`, `docs/architecture/components.md` | Misleads design/review | Updated to distinguish current hybrid app and remaining target work | Doc review against `apps/web`, `packages/contracts` |
| B-02 | Architecture overview framed the directory only as a target design | `docs/architecture/README.md` | Current vs target ambiguity | Add links to `current-state.md`, `target-state.md`, and clarify status | Doc review |
| B-03 | Security boundary listed P05/P06 gaps as still current | `docs/architecture/security-boundaries.md` | Understates implemented controls and overstates remaining gaps | Update auth/workspace status and keep real limits (no OAuth/MFA, no RLS, no sandbox) | Cross-check `auth/service.py`, tests |
| B-04 | Agent runtime called P09 state model “target” after implementation | `docs/architecture/agent-runtime.md` | Confuses implemented `AWAITING_APPROVAL` and pending hardening | Mark implemented contract and list remaining gaps only | Cross-check `orchestrator.py`, `P09_GATE.md` |
| B-05 | `PROJECT_STATUS.md`, `REMAINING_WORK.md`, `TECHNICAL_DEBT.md`, and older release audits contain stale counts/statuses | e.g. `PROJECT_STATUS.md` says 363/366 tests, P11/P12 pending, older CI missing Playwright/coverage | Contradictory project truth | Reconcile central status docs with current gate/evidence; mark older audits historical/superseded | Search for stale counts/status terms; doc review |
| B-06 | Root `README.md` uses “launch-ready asset” wording not supported by external evidence | `README.md` status paragraph | Overclaim | Temper to locally verified beta; keep pending external items explicit | Review status wording |
| B-07 | `/api/v1` docs mention idempotency/“planned” inconsistently | `api-boundaries.md`, `ADR-0007-api-boundaries.md`, `docs/decisions/README.md` | Confuses implemented read façade with future writes | State read-only implemented façade and pending mutations/idempotency | Match `api_v1.py` routes and tests |
| B-08 | Storage documentation lists older per-domain DB assumptions | `data-model.md` vs `GatewayState` storage paths | Misleads backup/migration work | Document actual `.ops` stores and Alembic scope; keep target mapping separate | Compare `config.py`, store initializers |
| B-09 | Older acceptance/audit docs conflict with final P11/P12/P13 local evidence | `docs/release/COMPLETION_AUDIT.md`, `FINAL_COMPLETION_MASTER_AUDIT.md` vs `P11/P12_ACCEPTANCE_REPORT.md`, `P13_GATE.md` | Risk of stale conclusions in review | Mark historical snapshots with superseded-by links; do not delete | Cross-reference review |
| B-10 | Test counts/coverage drift after Phase A entrypoint additions | 2026-12-19 run: 387 passed, 1 skipped, 84.66%, ruff 450 files, mypy 139; 2026-12-20 run: 395 passed, 1 skipped, 84.64%, ruff 451 files, mypy 139, web 39, a11y 54 authenticated combos; 2026-12-21 stabilization: 448 passed, 1 skipped, 84.18%, ruff 491 files, mypy 158, web 59/12 files, Alembic head 0003 | Status docs lag | Record latest numbers and date; keep gate-specific counts scoped to their run | Result of fresh verification commands |

## 3. Safety-preserving cleanup sequence

### Phase B1 — Documentation truth pass (completed 2026-12-19)

Scope: architecture docs and central operational status only.

1. Keep new canonical documents:
   - `docs/architecture/current-state.md`
   - `docs/architecture/target-state.md`
   - `CLEANUP_PLAN.md`
2. Update existing architecture docs to remove stale “planned” labels and cross-link canonical docs:
   - `docs/architecture/README.md`
   - `docs/architecture/system-context.md`
   - `docs/architecture/components.md`
   - `docs/architecture/security-boundaries.md`
   - `docs/architecture/agent-runtime.md`
   - `docs/architecture/data-model.md` (storage inventory)
   - `docs/architecture/api-boundaries.md` (read-only façade vs pending mutations)
   - `docs/decisions/README.md`, `ADR-0007-api-boundaries.md` (status wording only)
3. Reconcile central status docs with latest verified evidence:
   - `PROJECT_STATUS.md`
   - `REMAINING_WORK.md`
   - `TECHNICAL_DEBT.md`
   - `README.md` status summary
4. Annotate historical audits instead of rewriting them:
   - `docs/release/COMPLETION_AUDIT.md`
   - `docs/release/FINAL_COMPLETION_MASTER_AUDIT.md`
   - `docs/release/FINAL_RELEASE_READINESS_REPORT.md`
   - `docs/release/RELEASE_READINESS_REPORT.md`
   - `docs/acceptance`/progress docs where stale checkboxes remain.

Verification: targeted grep for contradictory claims; read-through; no code/test changes expected.

### Phase B2 — Evidence and gate reconciliation (completed 2026-12-19)

1. Build a single criterion-by-criterion table for P11/P12/P13 using existing tests/gate reports; label `PASS (local)`, `ACCEPTED (local)`, `NOT CI-EXECUTED`, `BLOCKED`, or `NOT VERIFIED`.
2. Ensure P11/P12 acceptance reports and P13 gate link to the same commands and limits.
3. Check `docs/product/acceptance-criteria.md`, `feature-matrix.md`, `route-parity.md` for stale P11/P12/P13 checkboxes and labels.
4. Do not mark external blockers complete.

Verification: command outputs match recorded results; no unlabelled PASS claims.

### Phase B3 — Full local re-verification (completed 2026-12-19)

Result (2026-12-19): Python 387 passed / 1 skipped, 84.66% coverage (threshold 80%); ruff check pass, ruff format 450 files; mypy 139 source files; web typecheck/lint/build pass, web 35 passed with 63.59/54.69/59.96/63.6 coverage; Studio 31 passed; a11y 54 combos, 0 violations/overflow; Playwright system-Chrome smoke 1 passed. GitHub Actions remains NOT EXECUTED; Redis multi-instance/provider smoke not re-run in B3 (prior local evidence unchanged).

Follow-up verification (2026-12-20, after C-06/C-08 and docs updates): Python 395 passed / 1 skipped, 84.64% coverage with `-W error::ResourceWarning`; ruff check/format pass (451 files); mypy 139 source files; Studio 31 passed; web typecheck/lint/test/build pass, 39 tests with 65.2/55.54/63.14/65.16 coverage; a11y 54 authenticated combinations (temp gateway signup/onboarding), 0 violations/overflow; Playwright system-Chrome smoke 1 passed including `/models`, `/planner`, `/insights`, `/extensions`. GitHub Actions still NOT EXECUTED.

Follow-up verification (2026-12-20, after C-07 persistence and C-01 bounded façade mutations): Python 399 passed / 1 skipped, 84.82% coverage with `-W error::ResourceWarning`; ruff check/format pass (455 files); mypy 141 source files; focused persistence/API-mutation tests 4 passed; web typecheck/lint/build pass with 39 tests; Studio 31 passed; docs site 34 pages; a11y 54 authenticated combinations with 0 violations/overflow; Playwright system-Chrome smoke 1 passed. GitHub Actions still NOT EXECUTED; external blockers unchanged.

Latest local verification (2026-12-20, after account export, React settings, Mission task board, and workspace-root isolation fix): Python **416 passed / 1 skipped**, **84.99%** coverage (`-W error::ResourceWarning`); ruff check/format pass (**468 files**); mypy pass (**146 source files**); web typecheck/lint/test/build pass (**45 tests / 11 files**, 68.49/57.78/67.15/68.45 coverage); Studio 31 passed; VS Code 6 passed; docs site 34 pages; a11y 58 authenticated combinations with 0 violations/overflow; CDP smoke 12 steps; Playwright system-Chrome smoke 1 passed; `npm audit --audit-level=high` and `--omit=dev` 0 vulnerabilities; PostgreSQL migration smoke passed on ephemeral `postgres:16-alpine`; Linux source package + `SHA256SUMS` verified after rebuild; live isolated auth/account journey 15/15 (signup → session → project → email verify single-use → forgot-password `recover` out-of-band → CLI `auth reset` change → new sign-in → restart persistence); full isolated lifecycle **25/25** (`scripts/live_lifecycle_acceptance.py`, including account export check). The increment adds workspace-scoped account export (`GET /v1/ops/account/export`, contracts/SDK, React Settings download, `tests/unit/test_account_export.py`), server settings controls, Mission persisted task board, and non-default workspace root isolation. GitHub Actions still NOT EXECUTED; live external provider smoke, independent pentest/OS sandbox, staging deploy/rollback, PostgreSQL runtime, and native desktop packaging remain unverified external blockers.

Run and record:

```bash
.venv/bin/pytest -o addopts="" -q --cov=src/ops --cov-report=term-missing:skip-covered --cov-fail-under=80
.venv/bin/ruff check .
.venv/bin/ruff format --check .
.venv/bin/mypy src/ops
npm --prefix apps/web run typecheck
npm --prefix apps/web run lint
npm --prefix apps/web run test -- --run --coverage
npm --prefix apps/web run build
node --test web/studio/tests/*.test.js
npm run test:a11y
PLAYWRIGHT_EXECUTABLE_PATH=/usr/bin/google-chrome OPS_E2E_PORT=<port> node node_modules/@playwright/test/cli.js test --reporter=line
```

Run Redis/network-dependent checks only where the local Redis service is available, and label CI as not executed unless Actions runs.

### Phase B4 — Code and data debt (bounded, non-destructive)

| ID | Debt | Plan | Guardrails |
|---|---|---|---|
| C-01 | `/api/v1` reads and legacy `tasks` mapping | **Partially implemented locally 2026-12-20**: `POST /api/v1/runs` and `POST /api/v1/approvals/{id}/decision` delegate to task/approval services with SQLite `Idempotency-Key` replay/conflict handling (`api_idempotency`). Remaining mutations and physical entity cutover pending | Contract/regression tests in `test_api_v1_mutations.py`; no duplicate business logic |
| C-02 | Domain-scoped raw SQLite stores | Introduce repository/service seam incrementally; keep runtime SQLite until PostgreSQL design is approved and verified | Migrations reversible; preserve rows; no cross-store destructive consolidation |
| C-03 | `runs`/`conversations`/`messages` physical tables not cut over | Add repository cutover only after read/write parity tests and rollback plan | No duplicate writes; backups first |
| C-04 | Execution runner not sandboxed | Evaluate OS/container isolation with explicit threat model and deployment cost | Do not label current runner a sandbox; preserve allow-list behavior |
| C-05 | Provider-backed embeddings absent | Add adapter only with credential/security tests; keep deterministic fallback labelled | No live provider calls in unit tests; redact errors |
| C-06 | React stubs (`/models`, `/planner`, `/insights`, `/extensions`) | **Implemented locally 2026-12-20** with real services/contracts, shared SDK, and page tests; unused `ComingSoonPage.tsx` removed during the 2026-12-20 cleanup pass | Parity/a11y/E2E evidence; no fake data |
| C-07 | Process-local Studio controls/actions | **Closed locally 2026-12-20**: SQLite-backed `StudioStore` persists workspace-scoped controls and actions (`studio_controls`, `studio_actions`); force-switch consumption and unpin persist across restart (`test_studio_persistence.py`) | Restart/workspace tests; no unrelated data rewrite |
| C-08 | Managed service/test warnings (ResourceWarnings) | **Closed locally 2026-12-20**: SQLite connection lifecycles fixed across stores, gateway state, and tests; full suite passes with `-W error::ResourceWarning` | Separate from behavior changes; targeted tests then full suite |
| C-09 | CI not executed | Run workflow on a clean branch/runner only when authorized | Record real run URL/result; no local-only CI claim |

### Phase B5 — External validation and release gates (requires user authorization)

1. Live provider smoke using user-provided provider/model/env var names; record redacted result and never log secrets.
2. GitHub Actions execution on an authorized branch/commit.
3. OS sandbox proof and independent penetration test/IDOR review for the declared deployment.
4. Staging deployment and rollback drill (requires explicit approval; not part of cleanup).
5. Native desktop/VS Code packaging on verified hosts with signing/checksums.
6. Final release checklist, version alignment, artifacts, checksums, and explicit release approval.

## 4. Files intentionally protected from cleanup

- `.ops/*` and all databases, backups, logs, uploads, key references; `.git` history/configuration.
- `web/studio/**` (stable fallback per ADR-0002) until parity review and explicit approval.
- `P04_P05_GATE.md` through `P13_GATE.md`, acceptance reports, ADRs, historical audit docs, and existing tests.
- Third-party dependencies, generated bundles (`build/`, `dist/`, `node_modules/`, `.venv/`, `desktop/src-tauri/target/`) unless separately authorized and reproducible.
- All pre-existing untracked files in the dirty worktree; classify before any action.

## 5. Open decisions requiring explicit user input

- Provider credentials/env var names for live smoke.
- Whether PostgreSQL is in scope; current documented decision says unsupported runtime.
- Whether to execute CI on a branch/commit and which branch/PR workflow is authorized.
- Target deployment topology and acceptable execution-isolation mechanism (OS sandbox/container/host runner).
- Native platform scope (Linux, Windows, macOS, Android) and signing requirements.
- Release version, tag, artifact publication, and whether any commit/rewrite of repository state is allowed.

## 6. Redevelopment audit addendum (2026-12-21)

- **Phase 0 audit:** verified baseline typecheck/lint/web tests/build, `ops doctor`, startup/config tests, live mock gateway/Vite proxy, and absence of gitignored local config files. Backup created before changes: `/home/cherry/ops-backups/ops-phase0-20261221T043648Z.tar.gz` (all key `.ops/` data, 12M, sha256 `eedd9b9d90215d332c6b99ea835051e094541151297c501f3beecc47d429ed72`).
- **Phase 1 startup fixes:** added `scripts/ensure-local-config.sh`, `scripts/dev-web.sh`, `scripts/health.sh`; rewrote `scripts/dev.sh` and updated `scripts/open.sh`/`package.json`; added Vite proxy diagnostic logging; continued tests in `tests/unit/test_startup_lifecycle.py`. Local configs seeded from examples are gitignored and remain local.
- **No cleanup/deletion performed in this pass:** no source, data, historical docs, tests, or generated evidence removed; only new/updated files and scripts. `.ops` user data and existing dirty worktree preserved. No commit/tag/push/publish/deploy.
- **Remaining caches/temp policy unchanged:** only reproducible caches/temp dirs may be cleaned with separate approval; Phase 2+ product/UI consolidation and Phase 9 performance work remain open.
