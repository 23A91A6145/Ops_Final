# Feature matrix — spec vs. current repository

**Date:** 2026-12-21. Status reflects this working tree after Phase 5 optimizer stabilization (Alembic `0003_optimizer_evaluations`, routing/fallback caps, RouterPage states), account export, React server settings, Mission task board, workspace-root isolation fix, Studio persistence, and `/api/v1` bounded mutation additions; latest local verification is 448 passed / 1 skipped, 84.18% coverage; 59 web tests (12 files). Existing gate files remain authoritative; see `docs/architecture/current-state.md`.

Legend: **Implemented** · **Partial** · **Missing** · **External/Blocked** · **Excluded**.

Latest-prompt phase labels map onto existing roadmap labels as: P07 shell→P04, P08 auth→P05, P09 providers→P07, P10 router/quota→P08, P11 coding-agent→P09, P12 orchestration→P09/P10, P13 memory/index→P11, P14 benchmark/eval→P08/P13, P15 deployment→P14.

## 1. Platform and data

| Capability | Stage | Status | Evidence / gap |
|---|---|---|---|
| FastAPI gateway | P06 | Implemented | `src/ops/gateway/app.py`, `routes.py`, `studio.py` |
| OpenAI-compatible API | P07 | Implemented | `/v1/chat/completions`, `/v1/models` |
| Product API (`/v1/ops/*`) | P06 | Implemented | Studio/task/agent routes unchanged by P06 |
| Typed `/api/v1` façade | P06 | Implemented | Pagination/filter/sort/problem+json reads plus idempotent run creation and approval-decision mutations (`test_p06_data_api.py`, `test_api_v1_mutations.py`); remaining mutations/repository cutover pending |
| SQLite persistence | P06 | Implemented | Raw per-domain SQLite stores remain runtime persistence |
| SQLAlchemy | P06 | Partial | Used in Alembic migration DDL only, not as runtime ORM |
| Alembic migrations | P06/P08 | Implemented (SQLite) | `alembic.ini`, `migrations/` (head `0003_optimizer_evaluations`), `ops db`; SQLite up/down verified incl. data-preserving migration tests |
| PostgreSQL support | P14 | External/Blocked | Dialect-aware DDL exists; no Postgres runtime or credentials |
| Organizations/workspaces/ownership | P05/P06 | Implemented | Roles, workspace scoping, ownership columns/target tables |
| Pagination/filter/sort | P06 | Implemented | Uniform contract covered on `/api/v1` read endpoints |
| Audit events | P05/P06 | Implemented | Workspace-scoped audit endpoint and durable deletion event |
| Backup/restore | P14 | Partial | SQLite backup/integrity/restore CLI implemented and drilled locally on a temp copy; scheduled backups and Postgres restore unverified |

## 2. Identity and security

| Capability | Stage | Status | Evidence / gap |
|---|---|---|---|
| First-run local admin | P05 | Implemented | Signup gate and owner protection |
| Password hashing (PBKDF2) | P05 | Implemented | `auth/service.py` |
| Cookie sessions + CSRF | P05 | Implemented | Auth/session and mutation tests |
| Login throttling/lockout | P05 | Implemented | Configurable failure window/lockout |
| Email verification | P05 | Implemented | Local loopback flow; no external SMTP |
| Password recovery/reset | P05 | Implemented | Web flow plus `ops auth reset`; no token exposure in `/recover` |
| OAuth / MFA | P05 | Missing | Not implemented |
| Account deletion | P05 | Implemented | Scoped data/sessions removed; deletion audit preserved |
| Account data export | P05 | Implemented locally | Session-gated workspace-scoped export (`ops.account-export.v1`) of account/preferences/projects/tasks/memory/workflows with redaction list; contracts/SDK + React `/settings` download; excludes passwords/tokens/API keys/other workspaces (`test_account_export.py`, lifecycle `15_account_export`) |
| Host/Origin validation | P05 | Implemented | Gateway app and production guide |
| Secret store | P07 | Implemented | OS keyring/encrypted-file design |
| Medium security findings | P13 | Partial | Member-list exposure, lockout enumeration, PBKDF2 upgrades, email validation, defaults |

## 3. Providers and routing

| Capability | Stage | Status | Evidence / gap |
|---|---|---|---|
| Provider registry/adapters | P07 | Implemented locally | Capability contract, fixture tests, config/live probe separation, SSRF validation; no live real-provider smoke |
| Mock provider | P07 | Implemented | Tests use mocks only |
| OpenAI-compatible adapter | P07 | Implemented locally | Unit/contract tests pass; no live real-provider smoke |
| Model discovery | P07 | Implemented locally | Explicit Studio probe + catalog refresh; no live availability dashboard |
| Capability flags | P07/P08 | Implemented locally | Explicit provider/model flags and contract rejection tests; live provider data unverified |
| Credential masking | P07 | Implemented | API returns presence, never values |
| Quota tracking/forecast | P08 | Implemented | Quota/forecast tests pass |
| Deadline planner | P08 | Implemented | Planner tests pass |
| Adaptive router | P08 | Implemented | Router tests pass |
| Explain records | P08 | Implemented | Every decision produces an explain record |
| Circuit breaker/retry-after | P08 | Implemented locally | Bounded retries/backoff, `Retry-After` handling, per-model circuit breaker, `attempts`/`retries` in decision log; live per-provider headers unverified |
| Router Lab benchmarks | P08 | Implemented locally | Measured same-task compare endpoint, React `/router`, classic Studio panel; digests only, no prompt text; no live external benchmark claimed |

## 4. Agents and workspace

| Capability | Stage | Status | Evidence / gap |
|---|---|---|---|
| Orchestrator + step agents | P09 | Implemented locally | Tests pass; no full browser E2E |
| Typed task state | P09 | Implemented | Agent state models |
| Checkpoints/resume/cancel | P09 | Implemented locally | Tests pass; approval records, React `/mission` approval inbox, and classic Studio approval inbox are implemented |
| Tool-format normalisation | P09 | Implemented | Handoff module |
| File tools | P10 | Implemented locally | Guarded list/read/search/write/replace; optimistic save/delete conflicts; required digest-checked deletion; UTF-8 text upload; byte downloads; workspace history and rollback |
| Path/secret write guard | P10 | Implemented | Workspace and profile modules |
| Diff generation | P10 | Implemented | Workspace/coding modules |
| Project import (Git clone) | P10 | Implemented locally | URL validation, branch listing/selection, guarded clone |
| Interactive terminal | P10 | Implemented locally | Allow-list, metachar/traversal rejection, timeout, output cap, audit; not a sandbox |
| Git status/diff/stage/commit | P10 | Implemented locally | Status, diff, branches, stage, commit; destructive/remote ops require approval |
| Monaco editor/tabs | P10 | Implemented locally | React Workspace tab with Monaco, tabs, search, diagnostics, diff; classic Studio workspace tabs |
| Approval UI for writes | P10 | Implemented | Approval records, React `/mission` inbox, classic Studio inbox, and workspace Git approval gate |
| Mission task board | P09 | Implemented locally | React `/mission` lists persisted tasks and loads a selected task/project root into the run form (`p09-mission.test.tsx`); task API/planner unchanged |
| Rollback | P10 | Implemented locally | History with conflict-checked restore and audit |

## 5. Memory, context, intelligence

| Capability | Stage | Status | Evidence / gap |
|---|---|---|---|
| Conversation/session context | P11 | Implemented | Context builder with scoped memory evidence |
| Project memory files | P11 | Implemented locally | Session memory files redacted, listable, deletable by workspace |
| Project memory entries | P11 | Implemented locally | SQLite per-user/workspace/project store with trust labels, policy-kind rejection, redaction, retention |
| Token budgeting/compaction | P11 | Implemented | Context and compactor modules |
| File index/symbols/search | P11 | Implemented locally | Scoped FTS5 index, ignore-aware discovery, schema migration, scoped stats/delete/search |
| Embeddings/vector search | P11 | Implemented locally / partial | Opt-in deterministic local hash embeddings plus provider-backed embedding build/search wired into memory index API and React `/memory` (mock-provider tested); live provider quality unverified |
| Ignore rules/exclusions | P11 | Implemented | Ignore rules, hidden paths, secret paths, and exclude globs skipped |
| Memory inspection/deletion UI | P11 | Implemented locally | React `/memory` and classic Studio Memory view: add/delete/clear, index build/search, session file deletion |
| Memory poisoning defenses | P11 | Implemented locally | Untrusted labels, policy rejection, delimiter escaping, context evidence-not-policy tests |

## 6. Product surfaces

| Capability | Stage | Status | Evidence / gap |
|---|---|---|---|
| Classic Studio SPA | P04/P12 | Implemented | 31 Node tests locally; includes Memory and Workflows views |
| React app at `/next` | P04/P05/P08/P09/P10/P11/P12 | Implemented shell + auth + all documented routes | P04 shell, P05 onboarding + `/settings` server controls/account export, P08 `/quota`/`/router`, `/models` (provider key save/remove for admins), P09 `/mission`/`/planner` (persisted task board in `/mission`), P10 `/session` workspace tools, P11 `/memory` (provider embedding selector), P12 `/workflows`/`/insights`, `/projects`, and `/extensions` implemented with shared contracts and page tests; classic Studio remains fallback and unused `ComingSoonPage.tsx` was removed |
| Landing page | P04/P14 | Missing | No marketing/landing route |
| Projects/Memory pages | P06/P11 | Implemented locally | React `/projects` supports create, git import, overview (tasks/memory/workflows/activity), settings, archive/restore, and delete-with-file-preservation confirmation; React and classic Studio memory pages include scoped entries, index search/build, and optional provider embeddings |
| Usage page | P08/P12 | Implemented locally | React `/quota` and classic quota map render tracked limits, resets, and labelled forecasts |
| Workflow board | P12 | Implemented locally (accepted) | Persisted workflow/tasks/citations/approval gates and planning-only release-readiness; React `/workflows` and classic Studio `#/workflows`; no deploy/publish action |
| Account page | P05 | Implemented | Onboarding account panel |
| Command palette/shortcuts | P04 | Implemented | React and classic palettes |
| Accessibility pass | P04/P13 | Implemented for routes | 58 authenticated combos (temp gateway signup/onboarding), axe-core WCAG A/AA, no overflow; Playwright smoke passes locally including `/projects`; GitHub Actions execution unverified |
| PWA/service worker | P04 | Implemented | Classic Studio assets |
| Desktop Tauri source | P14 | Partial | Native build blocked by GTK/WebKit |
| VS Code extension | P14 | Partial | Source and 6 tests; webview live run unverified |
| CLI | P09/P14 | Implemented | Includes auth, keys, hub, eval, `db` commands |
| Docs site | P14 | Implemented | 34 pages |

## 7. Quality and release

| Capability | Stage | Status | Evidence / gap |
|---|---|---|---|
| Backend tests | P13 | Implemented | 448 passed / 1 skipped locally, 84.18% coverage with `-W error::ResourceWarning` (includes P06–P13 focused tests, optimizer/migration tests, project APIs, provider embedding tests, account export test, Phase A entrypoint tests, SQLite lifecycle, Studio persistence, and API v1 mutation tests) |
| React tests | P13 | Implemented | 59 web tests pass locally (12 files) with 66.69/56.06/64.76/66.99 coverage |
| Studio tests | P13 | Implemented | 31 tests pass locally |
| VS Code tests | P13 | Implemented | 6 tests pass (prior local evidence) |
| E2E browser automation in CI | P13 | Partial | CDP + Playwright system-Chrome smoke pass locally; CI jobs configured; GitHub Actions NOT EXECUTED |
| Security test suite | P13 | Partial | Targeted auth/CSRF/isolation regressions and OWASP LLM assessment; no independent pentest/certification |
| Coverage report gate | P13 | Implemented locally | 80% backend threshold enforced locally (84.18% on 2026-12-21 stabilization run) and configured in CI; web coverage thresholds pass locally; Actions not executed |
| Performance benchmarks | P13 | Partial | Synthetic eval/replay only; local performance/RSS/Redis evidence recorded |
| Production Postgres deploy | P14 | External/Blocked | SQLite only; migration smoke script/CI job added (`scripts/check_postgres.py`) but app runtime unsupported/unverified |
| Cross-platform installers | P14 | Partial | Source archive prepared; no signed artifacts |
| Release candidate process | P14 | Partial | Checklist/docs exist; no tag/release |

## 8. Summary

- **Implemented and verified locally:** gateway, `/api/v1` reads and bounded idempotent run/approval mutations, persisted Studio controls, account export + React server settings, persisted Mission task board, Alembic SQLite migrations, auth/roles/workspace isolation, shell/palette/Monaco, router/quota/gates, bounded resilience and measured Router Lab with React `/quota` + `/router`, docs/tests.
- **Partial:** remaining façade mutations/repository cutover, Postgres runtime, live provider availability/embedding quality, desktop/VS Code, QA/release engineering, classic account/settings parity depth; SDLC workflows are accepted locally (no deploy/publish action). Documented React routes are service-backed including `/projects`.
- **Missing / NOT VERIFIED:** verified OS sandbox, GitHub Actions execution, independent pentest, live provider credentials smoke, staging deploy/rollback, native packaged installers, OAuth/MFA.
- **Excluded:** payments, auto-deploy, key rotation to bypass limits, unsandboxed shell, model training.
