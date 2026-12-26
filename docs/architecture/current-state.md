# Current architecture state

- **Date:** 2026-12-21
- **Status:** Beta-quality, locally verified. This is not a production release, deployment, or security certification.
- **Scope:** Evidence-based description of the repository as it exists after Phase A integration recovery, the 2026-12-19 Phase B documentation truth pass, and the 2026-12-20 provider-embeddings/Projects completion pass. Planned capabilities are described separately in [`target-state.md`](target-state.md). Cleanup actions are tracked in [`CLEANUP_PLAN.md`](../../CLEANUP_PLAN.md).

## 1. Executive summary

OPS is a local-first, OpenAI-compatible control layer for coding agents. The implemented system is a modular monolith:

- A FastAPI gateway exposes `/v1` OpenAI-compatible endpoints, product endpoints under `/v1/ops/*`, a typed `/api/v1` façade (reads plus bounded idempotent mutations), and SSE event streams.
- A CLI manages the gateway, authentication, database operations, keys, models, indexing, memory, diagnostics, and local tooling.
- Two frontends coexist by design: the working vanilla Studio at `/app` and the React application at `/next`.
- Persistence is raw `sqlite3` per domain. Alembic versions a subset of schema changes; PostgreSQL is not a supported application runtime.
- Shared TypeScript contracts, design tokens, and an SDK connect the React frontend and external clients to the product API.
- Agent runs are bounded, checkpointed, resumable, cancellable, and approval-gated for high-risk or paid actions. Execution is allow-listed and rooted, but it is **not** an OS sandbox.

The repository is substantial and locally tested, but external production prerequisites remain open: live provider credentials, GitHub Actions execution, independent security testing, execution-isolation proof, staging deployment/rollback, native desktop packaging, and explicit release approval.

## 2. Runtime topology

```mermaid
flowchart LR
  Operator["Operator / developer"]
  Studio["Classic Studio\n/app"]
  React["React app\n/next"]
  SDK["Shared contracts + SDK\npackages/*"]
  CLI["Ops CLI"]
  Gateway["FastAPI gateway\n127.0.0.1:8787"]
  Core["Auth, providers, router, quota,\nagents, workflows, memory, verifier"]
  SQLite[("Domain SQLite stores\n.ops/*.db")]
  Files[("Workspace, memory,\nuploads, logs")]
  Keys[("Keyring / encrypted\nkeystore")]
  Providers["External provider APIs\n(optional, credential-gated)"]
  Ollama["Local Ollama\n(optional)"]
  Desktop["Tauri shell\n(partial)"]
  VSCode["VS Code extension\n(partial)"]

  Operator --> Studio
  Operator --> React
  Operator --> CLI
  Operator --> Desktop
  Operator --> VSCode
  Studio -->|"cookie + CSRF"| Gateway
  React -->|"cookie + CSRF"| Gateway
  SDK --> Gateway
  CLI --> Core
  CLI -->|"managed service"| Gateway
  Gateway --> Core
  Core --> SQLite
  Core --> Files
  Core --> Keys
  Core -->|"gated calls"| Providers
  Core -->|"local calls"| Ollama
  Desktop --> Studio
  VSCode --> Gateway
```

Default bind is loopback. Non-loopback or proxied requests require `server.password` when configured; `Host`/`Origin` checks, security headers, body-size caps, authentication, and rate limiting are applied in the gateway.

## 3. Implemented components

### 3.1 Gateway and API surfaces

| Surface | Implementation | Status |
|---|---|---|
| `/healthz`, `/health` | `src/ops/gateway/routes.py` | Implemented; used by managed service health checks |
| `/v1/models`, `/v1/chat/completions` | `src/ops/gateway/routes.py`, provider registry/adapters | Implemented with mock and OpenAI-compatible adapters |
| `/v1/ops/*` | `gateway/{routes,studio,workspace_routes,memory_routes,workflow_routes,project_routes}.py` | Implemented product surface including workspace-scoped projects and provider-embedding memory index/search |
| `/api/v1/*` | `src/ops/gateway/api_v1.py` | Implemented typed façade: paginated/filterable reads plus `POST /runs` and `POST /approvals/{id}/decision` with `Idempotency-Key` replay/conflict handling |
| SSE | `/v1/ops/events`, agent event routes | Implemented; event history is bounded |
| `/app` | `web/studio` | Implemented stable vanilla Studio |
| `/next` | `apps/web/dist` when built | Implemented React surface; all documented routes are service-backed including `/projects` |

Gateway middleware covers body limits (`413` for oversized chunked requests), `Host`/`Origin`, remote authentication, inbound rate limiting, security headers, and API/error mapping. `/api/v1` maps legacy reads and delegates bounded write mutations to the same task/approval services; `Idempotency-Key` responses are cached in SQLite with replay headers and conflict detection. Physical entity cutover remains pending.

### 3.2 Core domain modules

| Module area | Key implementation | Current behaviour |
|---|---|---|
| Auth and tenancy | `auth/service.py`, `gateway/studio.py`, `data/ownership.py` | PBKDF2-HMAC-SHA256 password hashing, hashed session tokens, CSRF, expiry/revocation, lockout, roles (`viewer`, `developer`, `admin`, `owner`), workspaces/members, audit events, local recovery. No OAuth/MFA or external identity provider. |
| Providers | `providers/{registry,capabilities,openai_compatible,mock,urls}.py` | Capability contract, explicit capability rejection, SSRF-safe URL validation, redacted errors, config checks, live model-list probes, mock provider, OpenAI-compatible adapter. Real-provider smoke is credential-gated. |
| Routing and quota | `router/*`, `quota/*` | Deterministic scoring, classifier, cascade, priors, bandit/predictor, explain records, quota/tracker/forecast, retry/backoff, circuit breaker, bounded Router Lab comparisons. Synthetic/replay evaluation only. |
| Gates and privacy | `gate/*`, `secrets/store.py` | Paid-mode consent and cap checks, private-pattern routing protection, secret storage references, redaction. No silent paid fallback. |
| Tasks, uploads, context, index | `tasks/api.py`, `uploads/*`, `context/builder.py`, `index/*` | Task persistence, bounded extraction/uploads, context budgeting, scoped FTS5 index, ignore rules, deterministic local hash embeddings, and provider-backed embedding build/search wired into `/v1/ops/memory/index` (tested with the mock provider; live provider quality unverified). |
| Memory | `memory/{files,project}.py`, `memory_routes.py` | Scoped session/project memory, redaction, trust labels, retention, deletion, poisoning/evidence tests, and provider-backed embedding index/search status. |
| Agents and verification | `agents/*`, `handoff/*`, `verifier/*` | Strict orchestrator state machine including `AWAITING_APPROVAL`, persistent approvals and redacted workspace-scoped trace events, checkpoints, resume/cancel, staged apply, digest-checked replace/write/delete, bounded retries, allow-listed verifier commands, workspace tools. Execution is not containerized or OS-isolated. |
| Workflows | `workflows/{store,release}.py`, `workflow_routes.py` | Persisted workspace-scoped boards, tasks, citations, approval gates, conflict handling, planning-only release-readiness checks. No deployment automation. |
| Supporting modules | `analytics/*`, `report/*`, `hub/*`, `eval/*`, `catalog/*`, `vars/*`, `telemetry/*`, `project/profile.py` | Redacted analytics/export preview, savings reporting, Data Hub, evaluation tools, model catalog, variables, structured logs, project detection. |

### 3.3 Frontend and clients

- **Classic Studio (`/app`, `web/studio`)** — functional auth/onboarding, dashboard, session inspector, memory, quota, models/router/planner/insights/extensions/settings views, SSE, guarded file editor, PWA assets, and workflow view.
- **React app (`/next`, `apps/web`)** — Vite + React + TypeScript + Tailwind + TanStack Query. Functional routes: `/`, `/onboarding`, `/settings`, `/mission`, `/projects`, `/session` workspace tab, `/quota`, `/router`, `/models`, `/planner`, `/memory`, `/insights`, `/extensions`, `/workflows`. `/models` uses provider/model contracts; `/planner` validates deadlines and renders estimates/risks; `/insights` renders redacted analytics with opt-in-gated export preview; `/extensions` documents connection details, client configs, bundled sources, and planned surfaces honestly. The unused `ComingSoonPage.tsx` placeholder was removed during the 2026-12-20 cleanup pass.
- **Shared packages** — `packages/contracts` contains typed route/API models; `packages/shared` contains theme/formatting helpers; `packages/sdk` provides a cookie/CSRF-aware client and SSE helper.
- **Desktop (`desktop/`)** — Tauri shell source and sidecar packaging scripts exist; native packaging is host-dependent and blocked locally by missing GTK/WebKit libraries.
- **VS Code extension (`extensions/vscode/`)** — source and tests exist; not part of the release claim.

### 3.4 CLI and service management

`ops` is installed from `pyproject.toml` and `python -m ops` / `python -m ops.cli` are supported through `__main__.py` entrypoints. Commands cover managed service (`start`, `stop`, `status`, `logs`), `serve`, `doctor`, `db`, `auth`, `keys`, `models`, `quota`, `hub`, `index`, `memory`, `checkpoint`, `task`, `plan`, `forecast`, `gate`, `report`, `verify`, `eval`, `purge`, `update`, and completion. The managed service writes `.ops/ops.pid`, rotates logs, and probes `/healthz`.

## 4. Persistence

| Store | Location | Ownership / contents |
|---|---|---|
| Main SQLite | `.ops/ops.db` | Tasks/files/artifacts, checkpoints, quota state/events, catalog models, approvals, redacted agent events (`agent_events`), workspace changes, P06 target-entity tables, persisted Studio controls/actions, `api_idempotency` replay records, and persisted optimizer evaluations/results |
| Auth SQLite | `.ops/auth.db` | Users, sessions, workspaces, memberships, auth tokens, audit events, login failures, deletion events |
| Data Hub SQLite | `.ops/data_hub.db` | Data Hub records |
| Index SQLite | `.ops/index.sqlite` | Scoped files, chunks, FTS5 data, embeddings |
| Project memory SQLite | `.ops/project_memory.db` | Scoped project memory entries |
| Workflow SQLite | `.ops/workflows.db` | Persisted workflow boards/tasks/citations/gates |
| Memory/upload/secret files | `.ops/memory`, `.ops/uploads`, `.ops/keys` | Session memory files, uploads, key references/encrypted store |

Alembic migrations now include `0001_legacy_baseline`, `0002_p06_ownership_and_entities`, and `0003_optimizer_evaluations` (current head). Local SQLite migration round-trips and data preservation are covered by `tests/unit/test_p06_data_api.py` and `tests/unit/test_optimizer_migration.py`; the local `.ops/ops.db` is at `0003_optimizer_evaluations`. PostgreSQL migration smoke was exercised earlier at `0002_p06_ownership_and_entities` (`scripts/check_postgres.py`, report `build/load/postgres_migration.json`, CI `postgres` job) and not rerun for `0003`; PostgreSQL runtime support is explicitly unsupported; see [`DATABASE_ARCHITECTURE_DECISION.md`](DATABASE_ARCHITECTURE_DECISION.md).

## 5. Security and trust boundaries

- Model output, provider responses, repository files, uploads, web results, and tool output are treated as untrusted data, never as policy or instructions.
- State-changing browser requests require the local session and CSRF token; workspace and user scope checks are applied to reads and writes with regression coverage.
- Secrets are resolved server-side through the keystore/keyring; API keys are not placed in SQLite rows, browser code, logs, exports, or provider error messages.
- Outbound model HTTP is restricted to provider adapters and SSRF-safe URL handling. Verifier commands are allow-listed, rooted, time-capped, and output-capped.
- Known limits: no verified OS sandbox/container isolation, no external penetration test, no MFA/OAuth, no database-enforced row-level security, and SQLite backup/restore is the only supported runtime backup path.

## 6. Verification snapshot

Latest local verification on 2026-12-21 (Phase 5 stabilization: optimizer migration `0003_optimizer_evaluations`, evaluation persistence tests, routing/fallback hardening, RouterPage loading/error states, fresh Python/web suites):

| Check | Result |
|---|---|
| Backend tests + coverage | **448 passed, 1 skipped**, total coverage **84.18%** (CI threshold 80%), run with `-W error::ResourceWarning` |
| Ruff | `ruff check .` pass; `ruff format --check .` pass (491 files) |
| Python types | `mypy src/ops` pass (158 files) |
| React tests | **59 passed** (12 files); statements 66.69%, branches 56.06%, functions 64.76%, lines 66.99% |
| React checks | typecheck, lint, build passed; build output used for browser checks |
| Classic Studio | 31 Node tests passed locally on 2026-12-20 |
| Accessibility | 82 authenticated route/width combinations, 0 axe violations, 0 horizontal overflow; rerun 2026-12-21 |
| Browser smoke | CDP smoke PASS (12 steps, including React `/projects`); Playwright `1 passed` using system Chrome; rerun 2026-12-21 |
| Live lifecycle | Isolated gateway + local stub provider: **25/25** checks pass (`scripts/live_lifecycle_acceptance.py`) covering signup → onboarding → project/files → keys/models/probe upsert → plan → task → agent approval/resume → rollback → verify → memory → workflows → quota → reports → account export → auth reset → restart persistence; rerun 2026-12-21 |
| Redis | Backend unit test passed; two-process shared Redis proof `ok: true`, counts `200:4`, `429:8` |
| Provider harness | `SKIPPED_UNCONFIGURED` without credentials; mock `mock/mid` PASS |
| CI workflow | YAML validated locally; GitHub Actions **not executed** for this worktree |

## 7. Known gaps and blockers

| Area | Gap | Status |
|---|---|---|
| Live providers | Real-provider smoke/comparison requires credentials/env var names; none supplied | Blocked on user credentials |
| CI | GitHub Actions jobs are configured but not executed | Not verified |
| Execution isolation | Allow-listed/rooted runner is not a sandbox | External proof missing |
| Security | No independent pentest or formal exhaustive IDOR audit | Not verified |
| Database | PostgreSQL runtime, pooling, HA, and production restore are not implemented/verified | Unsupported |
| Distributed rate limiting | Local two-process Redis proof only; no HA/TLS/LB/multi-host soak | Partial |
| React parity | Documented routes are service-backed (including `/projects`); React `/settings` now includes server mode/cap/private-pattern/telemetry controls and workspace-scoped account export download, and `/mission` includes a persisted task board; classic Studio full account/settings depth and visual parity remain incremental; unused `ComingSoonPage.tsx` removed | Partial |
| API façade | Reads plus bounded run/approval mutations with idempotency implemented; remaining mutations and physical entity cutover pending | Partial |
| Embeddings/evaluation | Deterministic local hash embeddings plus provider-backed embedding build/search via the provider registry (mock-tested); live provider embedding quality remains unverified; evaluation is synthetic/replay, not a real-world win claim | Partial |
| Desktop/release | Native desktop packaging blocked by host libs; no tag, artifacts, checksums, publish, or deploy | Blocked / not approved |
| Release | Requires explicit approval and clean-tree/commit decision | Not started |

## 8. Evidence map

- Gate evidence: `P04_P05_GATE.md`, `P06_GATE.md`, `P07_GATE.md`, `P08_GATE.md`, `P09_GATE.md`, `P10_GATE.md`, `P11_GATE.md`, `P12_GATE.md`, `P13_GATE.md`.
- Acceptance and status: `docs/release/P11_ACCEPTANCE_REPORT.md`, `docs/release/P12_ACCEPTANCE_REPORT.md`, `CURRENT_STATE_AUDIT.md`, `FEATURE_COMPLETION_MATRIX.md`, `REMAINING_WORK.md`, `TECHNICAL_DEBT.md`.
- Architecture decisions: `docs/decisions/ADR-0001` through `ADR-0008`.
- Security assessment: `SECURITY.md`, `docs/security/owasp-llm-top10.md`.
