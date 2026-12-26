# Testing and Quality Report

- **Date:** 2026-12-21
- **Workspace:** `/home/cherry/Ops/ops`
- **Host:** Linux, Python 3.14.4 (`.venv`), Node v24.18.0, Chrome `/usr/bin/google-chrome`
- **Scope:** Phase 0 baseline, Phase 1 startup/integration, and Phase 5 optimizer stabilization changes (fresh full Python/web verification on 2026-12-21). External validation is listed separately as blocked/not rerun.

## Fresh verification — 2026-12-21 (this pass)

| Area | Command | Result |
|---|---|---|
| Python lint | `.venv/bin/ruff check .` | **PASS** (all checks passed) |
| Python format | `.venv/bin/ruff format --check .` | **PASS** (491 files already formatted) |
| Python type check | `.venv/bin/mypy src/ops` | **PASS** (158 source files, no issues) |
| Python tests | `.venv/bin/pytest -q -o addopts="" -W error::ResourceWarning --cov=src/ops --cov-report=term-missing:skip-covered --cov-fail-under=80` | **PASS** (448 passed, 1 skipped, 37.45s; **84.18%** total coverage, threshold 80%) |
| Startup/config tests | `.venv/bin/pytest -q tests/unit/test_startup_lifecycle.py tests/unit/test_config.py` | **PASS** (13 passed) |
| Web typecheck | `npm run typecheck` | **PASS** (all workspaces) |
| Web lint | `npm run lint` | **PASS** (1 pre-existing `react-refresh/only-export-components` warning in `apps/web/src/lib/workspace-context.tsx`) |
| Web unit tests | `npm run test -w @ops/web -- --coverage --reporter=dot` | **PASS** (12 files, 59 passed; coverage 66.69% stmts / 56.06% branches / 64.76% funcs / 66.99% lines) |
| Migration compatibility | `.venv/bin/pytest -o addopts="" -q tests/unit/test_optimizer_migration.py` | **PASS** (3 passed; fresh DB, existing records, partial runtime schema; SQLite copy upgraded locally to `0003_optimizer_evaluations`) |
| PostgreSQL migration smoke | `OPS_TEST_POSTGRES_URL=postgresql+psycopg://ops:ops@127.0.0.1:55432/ops .venv/bin/python scripts/check_postgres.py --report build/load/postgres_migration.json` | **PASS** (ephemeral `postgres:16-alpine`; revision `0003_optimizer_evaluations`; upgrade/downgrade/upgrade; required tables verified) |
| PostgreSQL `0002→0003` idempotency/data preservation | disposable `postgres:16-alpine`; `alembic upgrade 0002`, manually create runtime optimizer tables with one eval/result row, `alembic upgrade head`, verify indexes/rows, rerun `upgrade head`, `downgrade 0002`, verify rows/tables preserved, `upgrade head` again | **PASS** (index set and row counts preserved) |
| Web build | `npm run build:web` | **PASS** (Vite build; non-blocking chunk-size warning for large Monaco/editor bundles) |
| A11y smoke | `npm run test:a11y` | **PASS** (82 authenticated page/width combinations; 0 violations; 0 horizontal overflow) |
| CDP E2E | `npm run test:e2e` | **PASS** (12 steps; report `build/e2e/report.json`) |
| Playwright E2E | `PLAYWRIGHT_EXECUTABLE_PATH=/usr/bin/google-chrome npm run test:e2e:playwright` | **PASS** (1 passed; 11.3s) |
| Lifecycle acceptance | `.venv/bin/python scripts/live_lifecycle_acceptance.py` | **PASS** (25/25 checks) |
| Source packaging | `OPS_PACKAGE_MODE=source bash scripts/package_linux.sh && (cd dist && sha256sum -c SHA256SUMS)` | **PASS** (source archive; `SHA256SUMS` verified `OK`) |
| Health probes | `npm run health` | **PASS** (gateway `/healthz`, `/v1/ops/version`, built `/next/`, Vite `/next/` all OK) |
| Local config seeding | `scripts/ensure-local-config.sh` via dev/open | **PASS** (created missing `ops.yaml`, `limits.yaml`, `provider_training.yaml` from examples without overwriting) |
| Gateway CLI baseline | `.venv/bin/ops doctor --config ops.yaml` | Healthy; 6 stale `limits.yaml` warnings (`verified_on` 21 days old) |
| Duplicate gateway safety | `.venv/bin/ops start --mock` while pid 19988 healthy | Clear error: `gateway is already running (pid 19988)`; no duplicate started |
| Unreachable-gateway health failure path | `OPS_PORT=8799 npm run health` | Clear failure output + hint; exit non-zero |
| Config duplication test | `tests/unit/test_startup_lifecycle.py` | Covers example copy/no-overwrite and unreachable `dev:web` warning |

### Phase 1 test additions

- `test_ensure_local_config_copies_examples_without_overwriting`
- `test_dev_web_warns_clearly_when_gateway_unreachable`
- Existing startup lifecycle coverage updated for `dev:web`, `open`, and `health` script wiring.

## Earlier local evidence (2026-12-20, not all rerun in this pass)

These were verified before the 2026-12-21 Phase 1 changes; they should be rerun before a full release acceptance:

| Area | Previous result |
|---|---|
| Python suite + coverage | 416 passed, 1 skipped, 84.99% |
| A11y/overflow smoke | 82 authenticated page/width combos, 0 axe violations, 0 overflow (2026-12-21 Phase 2) |
| Playwright system-Chrome smoke | 1 passed including new route pages and workspace flow (2026-12-21 Phase 2) |
| CDP E2E smoke | 12 steps OK |
| Playwright system-Chrome | 1 passed |
| Studio tests | 31 passed |
| VS Code extension tests | 6 passed |
| Docs site build | 34 pages |
| Live isolated auth journey | 15/15 |
| Live isolated full lifecycle (local stub provider) | 25/25 |
| Linux source package + SHA256SUMS | Built and checksum verified |
| `npm audit` (full + prod) | 0 vulnerabilities |

Commands for the above are documented in `FINAL_ACCEPTANCE_REPORT.md`; they were not fabricating external validation and remain local-only evidence.

## Known quality limits and notes

- **No real-provider tests:** live provider chat/stream/tool/vision/embedding smoke is **BLOCKED** on user-supplied keys/authorization; only mock/fixture/local-stub paths are tested.
- **No external CI/security validation:** GitHub Actions, external pentest, PostgreSQL runtime, OS sandbox, staging deploy, and desktop/macOS/Windows packaging are not verified here.
- **Stale limit metadata:** 6 `limits.yaml` provider entries need refresh from official sources.
- **Vite proxy diagnostic handler:** added in `apps/web/vite.config.ts`; typecheck/lint/build pass. A standalone duplicate Vite dev-server log check was not performed because the existing Vite process holds Vite's project command lock; the handler does not alter proxy behavior.
- **Build warning:** Vite reports chunks >500 kB (mainly Monaco editor language/worker bundles); build succeeds. Performance/code-splitting work is Phase 9 (`NOT STARTED`).
- **No commit/tag/push/publish/deploy** was performed.

## Phase 2 UI/architecture verification — 2026-12-21

| Area | Command | Result |
|---|---|---|
| Web unit tests + coverage | `npx vitest run --coverage` in `apps/web` | **PASS** — 12 files, 52 tests; 66.3% stmts / 55.21% branches / 64.29% funcs / 66.6% lines |
| New page regressions | `src/test/p15-new-pages.test.tsx` | **PASS** — 6 tests: Research validation/fetch, Providers config/probe + non-admin, Security admin/non-admin, Benchmarks aggregation |
| Web typecheck | `npm run typecheck` | **PASS** (web, contracts, sdk, shared) |
| Web build | `npm run build:web` | **PASS** (Vite build; non-blocking Monaco chunk-size warning) |
| Accessibility (prior local run, not rerun in stabilization) | `npm run test:a11y` | **PASS** — 82 authenticated page/width combinations, 0 violations, 0 horizontal overflow |
| Browser E2E | `PLAYWRIGHT_EXECUTABLE_PATH=/usr/bin/google-chrome npm run test:e2e:playwright` | **PASS** — 1 passed (10.6s) |
| Workspace tree accessibility fix | `WorkspacePanel.tsx` | File-size text moved outside the row button so the accessible name is the filename and matches visible label; p10 regression passes |
| Python suite | unchanged frontend-only pass | Earlier this date: 424 passed, 1 skipped; ruff/format/mypy pass |

Phase 2 route coverage: all 20 routes are service-backed and visited by a11y; Playwright smoke appends heading checks for new routes and exercises research query/URL submission boundary, provider config check, workspace, agents, benchmarks, security, and optimizer/usage flows.

## Phase 3 workspace hardening verification — 2026-12-21

| Area | Command | Result |
|---|---|---|
| Python workspace hardening test | `.venv/bin/pytest -q tests/unit/test_p10_workspace_tools.py -k "workspace_conflict_upload"` | **PASS** (1 passed) |
| Web workspace hardening test | `npm run test --workspace @ops/web -- --run src/test/p10-workspace.test.tsx` | **PASS** (4 tests) |
| Python full suite | `.venv/bin/pytest -q -o addopts="" -W error::ResourceWarning` | **PASS** (424 passed, 1 skipped, 33.95s) |
| Web coverage suite | `npx vitest run --coverage` in `apps/web` | **PASS** (12 files, 52 passed; coverage 66.3% stmts / 55.21% branches / 64.29% funcs / 66.6% lines) |
| Web build | `npm run build:web` | **PASS** (non-blocking Monaco/editor chunk-size warning) |
| Accessibility | `npm run test:a11y` | **PASS** (82 authenticated page/width combinations, 0 violations, 0 overflow) |
| Browser E2E | `PLAYWRIGHT_EXECUTABLE_PATH=/usr/bin/google-chrome npm run test:e2e:playwright` | **PASS** (1 passed) |

Phase 3 hardening adds:
- `expected_sha256` optimistic concurrency for workspace writes and deletes, with `workspace_conflict` responses.
- `POST /v1/ops/workspace/file/upload` for UTF-8 text files (base64; existing paths require `overwrite`).
- `GET /v1/ops/workspace/file/download` for byte downloads with attachment headers and SHA-256.
- `POST /v1/ops/workspace/file/delete` with required digest-checked deletion and history rollback.
- Workspace path guards for `.git`, `.hg`, and `.svn` metadata.
- Workspace UI support for new files, uploads, downloads, deletes, conflict reload, and stale-save recovery.

## Phase 5 optimizer finalization + stabilization verification — 2026-12-21

| Area | Command | Result |
|---|---|---|
| Optimizer tests | `.venv/bin/pytest -o addopts="" -q tests/unit/test_part05_optimizer.py tests/unit/test_optimizer_migration.py` | **PASS** — 24 passed (21 optimizer + 3 migration) |
| Python full suite | `.venv/bin/pytest -q -o addopts="" -W error::ResourceWarning --cov=src/ops --cov-report=term-missing:skip-covered --cov-fail-under=80` | **PASS** — 448 passed, 1 skipped (37.45s), **84.18%** coverage |
| Python lint/format | `.venv/bin/ruff check . && .venv/bin/ruff format --check .` | **PASS** — 491 files formatted, no lint errors |
| Python types | `.venv/bin/mypy src/ops` | **PASS** — 158 source files |
| Alembic head | `.venv/bin/alembic heads` / `.venv/bin/alembic current` | **PASS** — `0003_optimizer_evaluations (head)`; local `.ops/ops.db` upgraded without data loss |
| Web unit tests | `npm run test -w @ops/web -- --coverage --reporter=dot` | **PASS** — 12 files, 59 tests (66.69/56.06/64.76/66.99 coverage) |
| Web typecheck | `npm run typecheck` | **PASS** — web, contracts, sdk, shared |
| Web lint | `npm run lint` | **PASS** — 0 errors, 1 pre-existing `react-refresh` warning in `workspace-context.tsx` |
| Web build | `npm run build:web` | **PASS** — non-blocking Monaco chunk-size warning |
| Accessibility (prior local run, not rerun in stabilization) | `npm run test:a11y` | **PASS** — 82 authenticated page/width combinations, 0 violations, 0 horizontal overflow |
| Browser E2E | `PLAYWRIGHT_EXECUTABLE_PATH=/usr/bin/google-chrome npm run test:e2e:playwright` | **PASS** — 1 passed (10.0s) |

Phase 5 finalization adds:
- `EvaluationStore` (`src/ops/optimizer/store.py`) persisting evaluation runs and per-case results in SQLite tables `optimizer_evaluations` / `optimizer_evaluation_results`, scoped by workspace with pagination/filtering.
- Evaluation endpoints: `POST /v1/ops/optimizer/evaluate` (alias `/evaluations`), `GET /v1/ops/optimizer/evaluations`, `GET /v1/ops/optimizer/evaluations/{eval_id}`, and `GET /v1/ops/optimizer/evaluations/{eval_id}/results`. Live evaluation requests return `400 live_evaluation_unsupported`; writes require CSRF and (when auth users exist) the `developer` role.
- `POST /v1/ops/optimizer/route` execution mode (`execute: true`) using MockProvider with retry/fallback/switches/failures recorded in decision history; `manual` policy enforces hard eligibility and reports requested policy in fallback explanations.
- Contracts/SDK evaluation types and methods (`optimizerEvaluate`, `optimizerEvaluations`, `optimizerEvaluation`, `optimizerEvaluationResults`) plus route execution types.
- RouterPage routing execution/preferred-model controls, execution details, estimated cost/latency, routing history with switches, mock evaluation runner/history, and per-case results.
- Backend tests added: route execution + decision persistence, provider failure fallback, evaluation persistence/list/detail/results pagination/filter/404/invalid input, direct store failure + workspace isolation, and auth/CSRF/developer-role/RBAC checks. Web tests added: SDK evaluation/route-execute calls and RouterPage execution/evaluation flows.

Known limits for this increment:
- Execution and evaluation verified only against the local MockProvider; no real external provider was called.
- Benchmarks are synthetic/mock (`benchmarks-v1`); live evaluation is rejected until a credentialed design is reviewed.
- Evaluation tables are created idempotently by `EvaluationStore` and versioned by Alembic revision `0003_optimizer_evaluations`; its downgrade is a deliberate data-preserving no-op. Migration tests cover fresh schema, existing records, and partial runtime schema. PostgreSQL migration smoke was not rerun for `0003`.
- Routing execution enforces `allow_fallback: false` (selected route only) and caps candidates to `1 + max_fallback_attempts`; failed candidates produce accurate attempts/retries in decision logs. RouterPage tests cover evaluation loading/error states.

## Phase 6 hardening verification — 2026-12-22

| Area | Command | Result |
|---|---|---|
| Focused concurrency + events | `.venv/bin/pytest -o addopts="" -q tests/unit/test_workspace_agent.py tests/unit/test_agent_events.py tests/unit/test_part06_agents.py tests/unit/test_p09_agent_hardening.py` | **PASS** — 47 passed |
| Full Python suite | `.venv/bin/pytest -q -o addopts="" -W error::ResourceWarning --cov=src/ops --cov-fail-under=80` | **PASS** — 464 passed, 1 skipped, **84.25%** coverage, no warnings |
| Python lint/format | `.venv/bin/ruff check . && .venv/bin/ruff format --check .` | **PASS** — 493 files formatted |
| Python types | `.venv/bin/mypy src/ops` | **PASS** — 159 source files |
| Web typecheck/lint | `npm run typecheck && npm run lint` | **PASS** — 0 errors, 1 pre-existing `react-refresh` warning in `workspace-context.tsx` |
| Web unit tests | `npm --prefix apps/web run test -- --run` | **PASS** — 12 files, 59 tests |

Added coverage:
- `tests/unit/test_workspace_agent.py`: `replace_in_file` with a correct digest, stale digest (`WorkspaceConflictError` with expected/current hashes), concurrent change detected after preview, missing file, malformed digest, and coding-runner conflict reporting. Tests were written first and failed before the implementation.
- `tests/unit/test_agent_events.py`: emission ordering and limits, workspace/session isolation, secret redaction, malformed/unserializable data, gateway restart reconstruction through two `GatewayState` instances, persistence-failure tolerance, an authenticated endpoint isolation check, and a full-path check that an agent run via `POST /v1/ops/agents/run` produces events readable from a fresh `GatewayState`. Tests were written first and failed before the implementation.
- Regression in `tests/unit/test_p09_agent_hardening.py` fixed by accepting the new `workspace_id`/`user_id` arguments on the patched `build_orchestrator`.

Known limits: no live provider or OS sandbox; `agent_events` table is created idempotently at runtime (no new Alembic revision, consistent with approvals/workspace-history); in-memory history remains the fallback for orchestrators built without the persistence listener; persisted events are redacted but are not an audit-grade tamper-proof log.

## Phase 6 history, rollback, diff viewer & isolation verification — 2026-12-22

| Area | Command | Result |
|---|---|---|
| Full Python suite | `.venv/bin/pytest -q -o addopts="" -W error::ResourceWarning --cov=src/ops --cov-fail-under=80` | **PASS** — 472 passed, 1 skipped (55.36s), **84.15%** coverage |
| Python lint/format | `.venv/bin/ruff check . && .venv/bin/ruff format --check .` | **PASS** — all checks passed, **494 files** already formatted |
| Python types | `.venv/bin/mypy src/ops` | **PASS** — 159 source files, no issues |
| Web typecheck | `npm run typecheck` | **PASS** — web, contracts, sdk, shared |
| Web lint | `npm run lint` | **PASS** — 0 errors, 1 pre-existing `react-refresh` warning in `workspace-context.tsx` |
| Web unit tests | `npm --prefix apps/web run test -- --run` | **PASS** — 13 files, 66 tests (9.96s) |
| Web build | `npm run build:web` | **PASS** — Vite build (5.10s; non-blocking Monaco chunk-size warning) |

Added/fixed in this pass:
- Fixed `POST /v1/ops/workspace/rollback` confirmation alignment across `MissionPage.tsx` (explicit `confirm: true`, clearing preview on session switch) and `tests/unit/test_p10_workspace_tools.py` (verifies `409 confirmation_required` before sending `confirm: True`).
- Formatted `src/ops/agents/workspace_history.py` and `tests/unit/test_agent_workspace_history.py` (`ruff format`), and fixed E501 in `test_agent_workspace_history.py`.
- Added `test_end_to_end_mock_agent_history_diff_preview_and_rollback` covering signup → mock agent edit → persisted history/diff → rollback preview → unconfirmed `409` → confirmed rollback → persisted `workspace_rollback` event.
- Fixed two failing assertions in `apps/web/src/test/diff-viewer.test.tsx` (empty diff rerender and `Load session` readiness check) and added a test verifying the confirm button is disabled when rollback preview reports a conflict.
- Completed execution-isolation review in `SECURITY_REVIEW.md` documenting guarded controls and unsandboxed boundaries.

## Phase 6 browser & accessibility verification — 2026-12-22

| Area | Command | Result |
|---|---|---|
| Accessibility / overflow | `npm run test:a11y` | **PASS** — 82 authenticated page/width combinations (incl. `/tasks` at 360/768/1280/1440px), 0 violations, 0 horizontal overflow (`build/a11y/report.json`) |
| CDP E2E smoke | `npm run test:e2e` | **PASS** — 12/12 steps (`build/e2e/report.json`) |
| Playwright E2E smoke | `PLAYWRIGHT_EXECUTABLE_PATH=/usr/bin/google-chrome npm run test:e2e:playwright` | **PASS** — 1 passed (7.2s test / 8.7s total) |

Scope notes (honest boundary):
- **Verified locally (real Chromium):** All 20 routes render across 4 viewport widths with 0 axe violations and 0 horizontal overflow; auth/CSRF/workflow/memory/projects/logout/login flows pass end-to-end against disposable mock gateways.
- **Verified with mock providers (`httpx` + Vitest/jsdom):** Agent edit → persistent workspace history → unified/side-by-side `DiffViewer` → rollback preview → unconfirmed `409` → confirmed rollback → restored file & persisted `workspace_rollback` event, plus conflict blocking and session-switch preview cleanup.
- **Not yet exercised interactively in Chromium:** `scripts/e2e_smoke.mjs` and `tests/e2e_playwright/smoke.spec.ts` do not yet drive an interactive agent run → `DiffViewer` mode toggle → rollback preview → rollback confirmation click sequence in a real browser.
- **Not verified with live providers:** Blocked on user-supplied credentials.
- **Not OS-sandboxed:** Subprocesses run as the current OS user (see `SECURITY_REVIEW.md`).

## Phase 7 Milestone 1 — Secure Research Data Fetcher verification — 2026-12-22

| Area | Command | Result |
|---|---|---|
| Focused fetcher + hub tests | `.venv/bin/pytest -o addopts="" -q tests/unit/test_hub_fetcher.py tests/unit/test_part03_hub.py` | **PASS** — 38 passed (0.69s) |
| Full Python suite | `.venv/bin/pytest -q -o addopts="" -W error::ResourceWarning --cov=src/ops --cov-fail-under=80` | **PASS** — 502 passed, 1 skipped (51.67s), **84.46%** coverage |
| Python lint/format | `.venv/bin/ruff check . && .venv/bin/ruff format --check .` | **PASS** — all checks passed, **495 files** already formatted |
| Python types | `.venv/bin/mypy src/ops` | **PASS** — 159 source files, no issues |
| Web typecheck | `npm run typecheck` | **PASS** — web, contracts, sdk, shared |
| Web unit tests | `npm --prefix apps/web run test -- --run` | **PASS** — 13 files, 66 tests |
| Web build | `npm run build:web` | **PASS** — Vite build (5.12s; non-blocking Monaco chunk-size warning) |

Added coverage (`tests/unit/test_hub_fetcher.py`, 30 tests using `httpx.MockTransport` and injected resolver; zero real network calls):
- HTTP/HTTPS acceptance; rejection of unsupported schemes, embedded credentials, and missing hostnames.
- Default redirect blocking (`301/302/303/307/308`), redirect-to-private/internal rejection, validated public hop following, and `max_redirects` cap.
- Loopback, IPv6 loopback, IPv4-mapped IPv6, private, link-local, unspecified, `localhost`, `*.localhost`, and `*.internal` rejection.
- Mixed-answer DNS validation and redirect DNS rebinding rejection.
- Oversized `Content-Length` rejection and early-aborting bounded streaming verification.
- Sanitized timeout and connection errors; sensitive header stripping.
- Genuine `ETag`/`Last-Modified` conditional `304 Not Modified` handling (fixed bug where `3xx` redirect blocking intercepted `304`); no synthetic ETag sent when server omits it.
- Cache TTL expiration and `max_cache_entries` eviction.

Residual limits: verified with mock transports only; `httpx` does not pin socket-level IP on TLS dial (peer IP verified after TCP connect before reading body); no OS-level egress firewall.

## Phase 7 Milestone 2 — Data Hub API, SDK & UI integration — 2026-12-22

| Area | Command | Result |
|---|---|---|
| Focused Hub API + store tests | `.venv/bin/pytest -o addopts="" -q tests/unit/test_hub_api.py tests/unit/test_part03_hub.py` | **PASS** — 12 passed (1.36s) |
| Full Python suite | `.venv/bin/pytest -q -o addopts="" -W error::ResourceWarning --cov=src/ops --cov-fail-under=80` | **PASS** — 506 passed, 1 skipped (47.93s), **84.49%** coverage |
| Python lint/format | `.venv/bin/ruff check . && .venv/bin/ruff format --check .` | **PASS** — all checks passed, **496 files** already formatted |
| Python types | `.venv/bin/mypy src/ops` | **PASS** — 159 source files, no issues |
| Web typecheck | `npm run typecheck` | **PASS** — web, contracts, sdk, shared |
| Web lint | `npm run lint` | **PASS** — 0 errors, 1 pre-existing `react-refresh` warning in `workspace-context.tsx` |
| Web unit tests | `npm --prefix apps/web run test -- --run` | **PASS** — 13 files, 69 tests |
| Web build | `npm run build:web` | **PASS** — Vite build (3.94s; non-blocking Monaco chunk-size warning) |
| Accessibility / overflow | `npm run test:a11y` | **PASS** — 82 authenticated page/width combinations, 0 violations, 0 horizontal overflow (`build/a11y/report.json`) |

Added coverage:
- `tests/unit/test_hub_api.py` (4 tests): unauthenticated `401` on all 4 endpoints, `viewer` read-only access with explicit `"scope": "global_catalog"`, no internal path exposure, pagination, stale detection (`age_days`/thresholds), provenance lookup and `404` on missing model, zero DB writes during GET, empty dataset, and malformed JSON datum resilience.
- `apps/web/src/test/sdk.test.ts`: SDK test for `hubSources`, `hubStale`, `hubProvenance`, `hubRuns` with pagination and model path handling.
- `apps/web/src/test/p15-new-pages.test.tsx`: `ResearchPage` Data Hub sources/trust/stale warnings test and `BenchmarksPage` provenance/stale/ingestion-runs separation test.

## Phase 7 Milestone 3 — Data quality, provenance & freshness — 2026-12-22

| Area | Command | Result |
|---|---|---|
| Focused Data Hub suite | `.venv/bin/pytest -o addopts="" -q tests/unit/test_hub_quality.py tests/unit/test_hub_api.py tests/unit/test_hub_fetcher.py tests/unit/test_part03_hub.py` | **PASS** — 45 passed (1.76s) |
| Seed quality audit | `validate_hub_seed(limits_example=Path('limits.yaml.example'), today=date(2026,12,22))` | **OK** — 0 errors, 31 honest warnings (`stale_date`, `unknown_url`, `unknown_price`, `non_http_url`, `missing_date`, `missing_confidence`, `unreferenced_source_url`, `fixture_benchmark_confidence`) |
| Full Python suite | `.venv/bin/pytest -q -o addopts="" -W error::ResourceWarning --cov=src/ops --cov-fail-under=80` | **PASS** — 509 passed, 1 skipped (58.36s), **84.48%** coverage |
| Python lint/format | `.venv/bin/ruff check . && .venv/bin/ruff format --check .` | **PASS** — all checks passed, **498 files** already formatted |
| Python types | `.venv/bin/mypy src/ops` | **PASS** — 160 source files, no issues |
| Web typecheck/lint/tests/build | `npm run typecheck && npm run lint && npm --prefix apps/web run test -- --run && npm run build:web` | **PASS** — 13 files / 69 tests, 0 lint errors (1 pre-existing warning), build OK |

Note: No UI files changed in Milestone 3; Milestone 2 a11y evidence (**82 combos / 0 violations / 0 overflow**) remains current.

## Phase 8 — Security, reliability & hardening verification — 2026-12-22

| Area | Command | Result |
|---|---|---|
| Focused security suites | `.venv/bin/pytest -o addopts="" -q tests/unit/{test_phase8_security,test_part05_verifier,test_rate_limit,test_secrets,test_p0_security_fixes,test_p13_security_regressions,test_part11_security}.py` | **PASS** — 40 passed (2.55s) |
| Full Python suite | `.venv/bin/pytest -q -o addopts="" -W error::ResourceWarning --cov=src/ops --cov-fail-under=80` | **PASS** — 516 passed, 1 skipped (46.90s), **84.48%** coverage |
| Python lint/format | `.venv/bin/ruff check . && .venv/bin/ruff format --check .` | **PASS** — all checks passed, **499 files** already formatted |
| Python types | `.venv/bin/mypy src/ops` | **PASS** — 160 source files, no issues |
| Web typecheck/lint/tests/build | `npm run typecheck && npm run lint && npm --prefix apps/web run test -- --run && npm run build:web` | **PASS** — 13 files / 69 tests, 0 lint errors (1 pre-existing warning), build OK (3.71s) |
| Dependency audit (npm) | `npm audit --audit-level=high` | **PASS** — 0 vulnerabilities |
| Dependency audit (Python) | `which pip-audit safety gitleaks` | **BLOCKED** — tools not installed locally |
| OS sandbox check | `which bwrap unshare docker` | Binaries present on host; not yet wired or integration-tested |

Added coverage (`tests/unit/test_phase8_security.py`, 7 tests):
- `MemoryRateLimiter` expired-key pruning and bounded `max_keys` eviction.
- `SecretStore` atomic `0o600` creation of `keystore.enc` and `keystore.index` with no plaintext secret written.
- `Verifier._validate` rejection of `--config=/etc/passwd`, `--output=../outside.txt`, `--cache-dir=/tmp/shared`, and `-c=/etc/hosts`.
- `Verifier.run` per-invocation isolated `TMPDIR` creation and cleanup.

## Phase 8 final security closure — 2026-12-22

| Area | Command | Result |
|---|---|---|
| Sandbox + rlimit (host kernel) | `.venv/bin/pytest -o addopts="" -v tests/unit/test_phase8_sandbox.py` (host) | **PASS** — 3/3 passed (0.30s): profile args, `RLIMIT_FSIZE`, real `bwrap` workspace R/W + hidden sibling secret + blocked network |
| Full Python suite (nested sandbox) | `.venv/bin/pytest -q -o addopts="" -W error::ResourceWarning --cov=src/ops --cov-fail-under=80` | **PASS** — 518 passed, 2 skipped (47.15s), **84.47%** coverage (`bwrap` test skips cleanly when unprivileged namespaces unavailable) |
| Python lint/format | `.venv/bin/ruff check . && .venv/bin/ruff format --check .` | **PASS** — all checks passed, **501 files** already formatted |
| Python types | `.venv/bin/mypy src/ops` | **PASS** — 161 source files, no issues |
| Zero-dep secret scan | regex scan across `src/`, `apps/web/src/`, `packages/`, `data_hub/` | **PASS** — 0 high-confidence hits |
| Python dep/secret scanners | `pip-audit`, `safety`, `bandit`, `semgrep`, `gitleaks` | **BLOCKED** — not installed locally |

Note: `src/ops/verifier/sandbox.py` is implemented and host-integration-tested, but NOT yet enabled as the default execution path in `Verifier.run` / `GitWorkspace`.

## Phase 8.5 — Sandbox integration & enforcement — 2026-12-22

| Area | Command | Result |
|---|---|---|
| Sandbox enforcement suite (host) | `.venv/bin/pytest -o addopts="" -v tests/unit/test_phase85_sandbox_enforcement.py` | **PASS** — 4/4 passed (0.28s): default fail-closed policy, no silent fallback, real `bwrap` R/W + `ro` + hidden secret + stripped env + blocked network, and blocked `.git/hooks/pre-commit` |
| Full Python suite (host, live `bwrap`) | `.venv/bin/pytest -q -o addopts="" -W error::ResourceWarning --cov=src/ops --cov-fail-under=80` | **PASS** — 523 passed, 1 skipped (44.43s), **84.53%** coverage |
| Python lint/format | `.venv/bin/ruff check . && .venv/bin/ruff format --check .` | **PASS** — all checks passed, **502 files** already formatted |
| Python types | `.venv/bin/mypy src/ops` | **PASS** — 161 source files, no issues |
| Web typecheck/lint/tests/build | `npm run typecheck && npm run lint && npm --prefix apps/web run test -- --run && npm run build:web` | **PASS** — 13 files / 69 tests, 0 lint errors (1 pre-existing warning), build OK (3.69s) |

## Phase 8.6 — Security tooling & final risk closure — 2026-12-22

| Area | Command | Result |
|---|---|---|
| Python dependency audit | `pip-audit -r scratch/ops-freeze.txt` (isolated scratch venv) | **PASS** — **0 known vulnerabilities** across 69 installed packages |
| Static security analysis | `bandit -r src/ops -ll` (isolated scratch venv) | **0 HIGH**, 25 MEDIUM triaged (2 real XML `B314` gaps fixed; rest parameterized SQL, blocklist literals, isolated `/tmp`, loopback `healthz`) |
| Expanded secret scan | regex scan (905 files, tracked + untracked, excluding caches/binaries/`.ops`) | **PASS** — 0 high-confidence hits |
| Full Python suite (host, live `bwrap`) | `.venv/bin/pytest -q -o addopts="" -W error::ResourceWarning --cov=src/ops --cov-fail-under=80` | **PASS** — 525 passed, 1 skipped (44.89s), **84.54%** coverage |
| Python lint/format | `.venv/bin/ruff check . && .venv/bin/ruff format --check .` | **PASS** — all checks passed, **503 files** already formatted |
| Python types | `.venv/bin/mypy src/ops` | **PASS** — 161 source files, no issues |
| Accessibility / overflow | `npm run test:a11y` | **PASS** — 82 authenticated page/width combinations, 0 violations, 0 horizontal overflow (`build/a11y/report.json`) |

Added tests (`tests/unit/test_phase86_security.py`, 2 tests): RSS/XML `<!DOCTYPE`/`<!ENTITY` rejection in `src/ops/hub/ingest/news.py`, and DOCX `<!DOCTYPE`/`<!ENTITY` + 5 MB XML cap in `src/ops/uploads/text.py`.

## Phase 9 — Product integration & UX verification — 2026-12-22

| Area | Command | Result |
|---|---|---|
| Web typecheck/lint/tests/build | `npm run typecheck && npm run lint && npm --prefix apps/web run test -- --run && npm run build:web` | **PASS** — 13 files / 69 tests, 0 lint errors (1 pre-existing warning), build OK (4.56s) |
| Playwright Phase 9 spec | `PLAYWRIGHT_EXECUTABLE_PATH=/usr/bin/google-chrome npx playwright test tests/e2e_playwright/mission_history.spec.ts` | **PASS** — 1 passed (5.2s): Research Hub, Benchmarks provenance, Agents sandbox/SDLC link, Tasks workspace history |
| Accessibility / overflow | `npm run test:a11y` | **PASS** — 82 authenticated page/width combinations, 0 violations, 0 horizontal overflow (`build/a11y/report.json`) |
| Python regression (retained from Phase 8.6) | no Python files modified in Phase 9 | **525 passed, 1 skipped (44.89s)**, **84.54%** coverage; `ruff`/`format` **503 files**; `mypy` **161 files** |

## Phase 10 — Production readiness & release engineering — 2026-12-22

| Area | Command / Check | Result |
|---|---|---|
| Alembic head | `.venv/bin/alembic heads` | **PASS** — `0003_optimizer_evaluations (head)` |
| SQLite backup/integrity/restore | `sqlite3.Connection.backup()` on disposable copy of `.ops/ops.db` | **PASS** — `backup_integrity: ok`, `restored_integrity: ok`, 39 tables match, revision `0003_optimizer_evaluations` |
| Local ASGI load benchmark | 100 req (10×10 conc), mock gateway, disposable DB | `/healthz`: **452.3 RPS** (p50 `18.80ms`, p95 `30.02ms`, p99 `31.12ms`); `/v1/models`: **422.0 RPS** (p50 `20.24ms`, p95 `31.93ms`, p99 `33.09ms`) |
| Eval smoke | `.venv/bin/python -m ops.eval.run --suite smoke --mock` | **PASS** — `.ops/eval/smoke_7.json` |
| Classic Studio tests | `node --test web/studio/tests/*.test.js` | **PASS** — 31/31 (195ms) |
| VS Code extension tests | `npm --prefix extensions/vscode test` | **PASS** — 6/6 (119ms); `.vsix` present |
| Linux source package | `(cd dist && sha256sum -c SHA256SUMS)` | **PASS** — `ops-0.1.0.dev1-linux-x86_64.tar.gz: OK` |
| Operational doctor | `.venv/bin/ops doctor --config ops.yaml` | Healthy (python 3.14.4, config OK, keyring OK, 271.1 GiB free; 6 expected stale `limits.yaml` warnings, stale PID file) |
| CI workflow audit | `.github/workflows/ci.yml` | Covers Python, Ruff, Mypy, pytest (80%), Gitleaks, Studio, web, `npm audit`, a11y, CDP E2E, Playwright, Redis, Postgres (`0003`), docs, VS Code, Linux package. Added `workers: 1` to `playwright.config.ts`. |

## Phase 11A — Complete end-to-end product acceptance — 2026-12-22

| Area | Command | Result |
|---|---|---|
| Isolated auth journey | `.venv/bin/python scripts/live_auth_acceptance.py` | **PASS** — **15/15** passed |
| Isolated lifecycle journey (host, live `bwrap`) | `.venv/bin/python scripts/live_lifecycle_acceptance.py` | **PASS** — **25/25** passed (after fixing 2 P1 defects below) |
| CDP E2E smoke | `npm run test:e2e` | **PASS** — **12/12** steps (`build/e2e/report.json`) |
| Full Python suite (host, live `bwrap`) | `.venv/bin/pytest -q -o addopts="" -W error::ResourceWarning --cov=src/ops --cov-fail-under=80` | **PASS** — **526 passed, 1 skipped (46.13s)**, **84.55%** coverage |
| Python lint/format | `.venv/bin/ruff check . && .venv/bin/ruff format --check .` | **PASS** — all checks passed, **504 files** already formatted |
| Python types | `.venv/bin/mypy src/ops` | **PASS** — 161 source files, no issues |

P1 defects caught and fixed during Phase 11A:
1. **`src/ops/verifier/sandbox.py` + `src/ops/verifier/runner.py`:** `build_bwrap_command()` hardcoded `PATH=/usr/local/bin:/usr/bin:/bin`, so `python -m pytest -q` inside `bwrap` resolved `/usr/bin/python` instead of the read-only bound `.venv/bin/python` (`No module named pytest`). Added `extra_path_dirs=(Path(sys.executable).parent,)` and regression test `test_verifier_prepends_venv_bin_to_sandbox_path`.
2. **`scripts/live_lifecycle_acceptance.py`:** `11_workspace_rollback` did not send `confirm: true` to `POST /v1/ops/workspace/rollback` after the Phase 6 confirmation gate. Updated to send `"confirm": True`.

## Phase 11B — External integration & release-readiness rerun — 2026-12-22

| Area | Command | Result |
|---|---|---|
| Full Python suite (host, live `bwrap`) | `.venv/bin/pytest -q -o addopts="" -W error::ResourceWarning --cov=src/ops --cov-fail-under=80` | **PASS** — **526 passed, 1 skipped (47.31s)**, **84.55%** coverage |
| Python lint/format/types | `.venv/bin/ruff check . && .venv/bin/ruff format --check . && .venv/bin/mypy src/ops` | **PASS** — **504 files** formatted, **161 source files** typed |
| Web typecheck/lint/tests/build | `npm run typecheck && npm run lint && npm --prefix apps/web run test -- --run && npm run build:web` | **PASS** — **13 files / 69 tests**, 0 lint errors (1 pre-existing warning), build OK (4.19s) |
| Seed quality audit | `validate_hub_seed(limits_example=Path('limits.yaml.example'), today=date(2026,12,22))` | **OK** — 0 errors, 31 honest warnings |
| Package checksum & VSIX | `(cd dist && sha256sum -c SHA256SUMS)` + `ls -lh extensions/vscode/*.vsix` | **PASS** — `ops-0.1.0.dev1-linux-x86_64.tar.gz: OK`, `.vsix` `18K` |
| Provider keys check | `.venv/bin/ops keys list` | All 9 providers `MISSING` (no secrets exposed, no live calls made) |

## Phase 11C — Final release candidate audit — 2026-12-22

| Area | Command / Check | Result |
|---|---|---|
| Linux archive content audit | `tar -tzf dist/ops-0.1.0.dev1-linux-x86_64.tar.gz \| grep ...` | **CLEAN** — zero `.env`/`.ops`/`.db`/`.sqlite`/`keystore`/`node_modules`/`__pycache`/`.venv` entries (built `2026-12-21 21:19`; rebuild before cutting a release) |
| VS Code VSIX content audit | `zipfile` inspection of `extensions/vscode/ops-adaptive-model-optimizer-0.1.0.vsix` | **CLEAN** — 10 entries, zero sensitive/dev files |
| Version consistency | `pyproject.toml`, `package.json`, `apps/web/package.json`, `extensions/vscode/package.json` | Consistent (`0.1.0.dev1` Python / `0.1.0` JS & VSIX) |
| Restricted-namespace CI check | `.venv/bin/pytest -o addopts="" -q tests/unit/{test_part05_verifier,test_phase8_sandbox,test_phase85_sandbox_enforcement}.py` (nested sandbox) | **3 failed, 10 passed, 3 skipped** — `Verifier.run` fails closed (`sandbox_status='unavailable'`); 3 live-`bwrap` tests skip cleanly; 3 `test_part05_verifier.py` cases fail only because default `sandbox_required=True` is enforced (all pass on host kernel) |
