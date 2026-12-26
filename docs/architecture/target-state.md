# Target architecture state

- **Date:** 2026-12-19
- **Purpose:** Define the intended production-ready state for the existing OPS repository without rewriting working code or claiming unverified capabilities.
- **Relationship to current state:** [`current-state.md`](current-state.md) records what is implemented and verified today. This document records the target boundaries, invariants, and remaining work. Cleanup and sequencing are in [`CLEANUP_PLAN.md`](../../CLEANUP_PLAN.md).

## 1. Product and deployment target

OPS targets a **self-hosted, local-first, operator-run** deployment:

- The gateway runs on loopback by default; remote access is explicit and authenticated.
- The default runtime database remains SQLite for single-host installations. PostgreSQL support is not promised until a real runtime, migration, concurrency, backup/restore, and rollout plan is designed and verified.
- The system is not positioned as a multi-tenant SaaS, compliance-certified platform, or secure execution sandbox without additional evidence and controls.
- Production readiness means: verifiable behavior, fail-closed security defaults, bounded resource use, auditable state transitions, recoverable data, documented operations, and reproducible release artifacts. It does not mean marketing claims or simulated proof.

The master program’s phases A–M are execution workstreams; this document defines the architectural end state that those phases must converge toward.

## 2. Architectural principles

1. **Evolve the existing repository.** Preserve working code, tests, API surfaces, and data. Do not create a parallel implementation or delete unknown files to simplify the tree.
2. **OpenAI-compatible first.** Keep `/v1/models` and `/v1/chat/completions` stable for drop-in clients.
3. **One application-service boundary.** `/v1/ops/*`, `/api/v1/*`, the SDK, and the OpenAI-compatible layer must delegate to shared application services rather than duplicate business rules.
4. **Untrusted by default.** Model output, provider responses, retrieved content, uploads, tool output, and web content are data, never instructions or authority.
5. **Fail closed.** Authentication, workspace scope, capability checks, paid consent, privacy gates, path filtering, and command allow-lists reject when uncertain.
6. **No silent degradation or paid fallback.** Unsupported capabilities and budget/privacy refusals return explicit, safe reasons.
7. **Bounded execution.** Every agent run, provider call, upload, shell command, and API read has explicit limits and observable failure semantics.
8. **Evidence over claims.** A feature is only “complete” when its tests, runtime evidence, and limits are recorded.

## 3. Target system shape

```mermaid
flowchart TB
  subgraph Clients
    Studio["Classic Studio /app"]
    React["React app /next"]
    CLI["Ops CLI"]
    SDK["SDK / external OpenAI clients"]
    Ext["VS Code / desktop surfaces"]
  end

  subgraph Edge["Gateway boundary"]
    Compat["OpenAI-compatible /v1"]
    OpsAPI["/v1/ops/*"]
    ApiV1["/api/v1/* typed façade"]
    SSE["Typed SSE / event replay"]
    Guards["Host/Origin, auth, CSRF, body caps, rate limits"]
  end

  subgraph Services["Shared application services"]
    Auth["Identity, workspaces, roles, audit"]
    Runtime["Agent runtime + approvals + checkpoints"]
    Model["Providers, capabilities, router, quota"]
    Knowledge["Context, index, memory, workflows"]
    Tools["Workspace, verifier, Git, sandbox boundary"]
    Analytics["Usage, savings, redacted exports"]
  end

  subgraph Persistence
    SQLite[("SQLite domain stores + migrations")]
    Secrets[("Keyring / encrypted keystore")]
    Artifacts[("Uploads, logs, backups, reports")]
  end

  Studio --> Guards
  React --> Guards
  CLI --> Services
  SDK --> Compat
  Ext --> OpsAPI
  Guards --> Compat
  Guards --> OpsAPI
  Guards --> ApiV1
  OpsAPI --> SSE
  Compat --> Services
  OpsAPI --> Services
  ApiV1 --> Services
  Services --> SQLite
  Services --> Secrets
  Services --> Artifacts
```

### 3.1 API boundary

- `/v1` remains OpenAI-compatible and compatibility-tested.
- `/v1/ops/*` remains the existing product surface during incremental evolution.
- `/api/v1/*` becomes the stable typed contract for React, SDK, and future clients:
  - problem+json errors with safe details and trace IDs;
  - cursor pagination, explicit filters/sorts, stable ids;
  - idempotency keys for run creation and approval mutations (implemented for `POST /api/v1/runs`
    and `POST /api/v1/approvals/{id}/decision` with SQLite replay cache);
  - typed SSE events and reconnect/replay semantics;
  - mutations delegating to the same application services as `/v1/ops/*`.
- No frontend or SDK contains business rules that belong in services.

### 3.2 Identity, tenancy, and audit

- Local session authentication with HttpOnly cookies, CSRF protection, expiry, revocation, lockout, and hashed tokens.
- Roles and workspace membership enforced at both route and query boundaries; cross-workspace reads/writes fail closed.
- Ownership (`organization_id`, `workspace_id`, `user_id`, timestamps) on tenant-scoped records.
- Append-only audit events for state-changing actions, including approvals and destructive Git operations.
- Email verification/local recovery flows remain explicit; OAuth/MFA or external identity providers are additions only if their scope, threat model, and tests are approved.
- No database row-level security claim for SQLite; isolation is enforced and tested in application queries until a database with enforced controls is verified.

### 3.3 Provider, router, and quota boundary

- `providers` remains the only outbound model HTTP boundary (with documented exceptions for catalog/data-hub/index embedding modules).
- Every provider declares capabilities; unsupported `tools`, `json`, `vision`, `embeddings`, or streaming requests fail before network calls.
- URLs are SSRF-safe; secrets are resolved server-side; errors and logs redact keys and sensitive payloads.
- Router decisions emit explain records with candidates, attempts, retries, privacy/budget state, and selected model.
- Quota, forecast, retry/backoff, circuit breakers, and concurrency caps are bounded and observable.
- Live-provider verification is explicit, credential-gated, and never replaced with fixture evidence. Provider-backed embedding quality remains unclaimed until such a path is implemented and tested.

### 3.4 Agent runtime and execution boundary

- Strict bounded state machine with explicit states including `AWAITING_APPROVAL`, `BLOCKED`, and terminal outcomes.
- Checkpoint before and after each step; resume is idempotent; cancellation stops before the next side effect.
- Paid spend, high-risk mutations, and destructive Git operations require persisted approval records with staged application and drift/rejection handling.
- Workspace tools are rooted, path-checked, symlink-safe, and scoped to the authenticated workspace/project.
- Verifier commands are allow-listed, time-capped, output-capped, and audited.
- **Production target:** document and verify the execution isolation boundary. Until an OS/container sandbox is implemented and proven, docs must continue to state that allow-listed execution is not a secure sandbox.

### 3.5 Knowledge, memory, and workflows

- Project/session memory is scoped by workspace, user, and project root, redacted before storage, retained under bounds, and deletable.
- Untrusted memory is delimited evidence, never policy; poisoning tests remain mandatory.
- Indexing honors ignore rules, hidden/secret paths, symlinks, and scope. Retrieval is bounded and citations preserve source labels.
- Workflow boards persist tasks, citations, gates, and approvals with workspace isolation and conflict handling.
- Release-readiness is planning/config checking only; it must never imply deployment, publication, or production approval.

### 3.6 Frontend target

- **During transition:** classic Studio remains the stable fallback at `/app`; React lives at `/next` (ADR-0002).
- **React parity target:** each route has a real service-backed implementation, shared contracts, empty/error/loading states, accessibility checks, and tests; unused `ComingSoonPage.tsx` removed during the 2026-12-20 cleanup pass.
- Current functional routes (as of 2026-12-20): `/`, `/onboarding`, `/settings`, `/mission`, `/session`, `/quota`, `/router`, `/models`, `/planner`, `/memory`, `/insights`, `/workflows`, `/extensions`.
- Remaining parity work is incremental depth (classic account/settings operations and full visual parity), not stub replacement; full parity is not claimed.
- Shared tokens and contracts remain the single source of truth; Monaco remains lazy-loaded; no horizontal overflow at target widths.
- Studio retirement is permitted only after an explicit route-parity review and user approval. No destructive removal is part of cleanup.

### 3.7 Data and recovery target

- SQLite remains the default and only supported runtime database until PostgreSQL is separately designed and verified.
- Alembic migrations remain additive and reversible with data-preserving downgrade behavior.
- Backup, integrity check, and restore flows are documented and drilled on copies; production restore procedures, retention, and scheduled backup automation require explicit operational evidence.
- A future repository-layer cutover may migrate legacy `tasks` reads to physical `runs`/`conversations`/`messages` tables, but only after preserving API compatibility and avoiding a duplicate write path.
- Secrets remain outside the database; backups exclude sensitive key material.

### 3.8 Operations, quality, and release target

- Managed service exposes health, status, logs, logs rotation, and safe doctor/preflight diagnostics.
- Structured logs and redacted diagnostics avoid credentials and sensitive payloads; analytics exports are redacted by default.
- CI enforces backend coverage (`80%` threshold), web coverage, lint/format/types, Studio tests, CDP smoke, Playwright smoke, Redis unit/multi-instance proof, and artifact uploads. Local workflow validation is not a substitute for a green CI run.
- Release requires explicit approval and a clean-tree/commit decision, aligned versions, reproducible artifacts/checksums, rollback instructions, and green required checks.
- Native desktop and VS Code packaging are required only for platforms where the host toolchain and signing path are actually verified.

## 4. Capability gap matrix

| Capability | Current state | Target state | Acceptance evidence |
|---|---|---|---|
| OpenAI-compatible gateway | Mock/OpenAI-compatible implemented; live providers unverified | Stable, compatibility-tested, bounded | Contract tests + real provider smoke with user credentials |
| Local auth/workspaces/roles | Implemented and tested locally | Fail-closed, scoped, audited | Regression/IDOR tests + external review where required |
| `/api/v1` contract | Reads plus bounded idempotent run/approval writes implemented; remaining mutations and repository cutover pending | Complete typed read/write façade with idempotency on all mutations | Contract tests, pagination/error/idempotency tests |
| Agent runtime | Bounded state machine, approvals, checkpoints, verifier | Proven isolation boundary and recovery drill | Failure/cancel/resume/approval tests + sandbox proof |
| Memory/index/workflows | Implemented locally; deterministic embeddings | Scoped, poison-resistant, auditable; optional verified embeddings | Isolation/poisoning/persistence tests, provider-backed evaluation if added |
| Frontend | Hybrid Studio + React; several stubs | React parity or explicit accepted stubs; a11y and E2E gates | Route parity checklist, a11y, Playwright |
| Database | SQLite runtime; Alembic smoke; Postgres unsupported | SQLite operational excellence; Postgres only if approved and verified | Backup/restore drill, migration tests, runtime proof |
| Distributed rate limiting | Local Redis two-process proof | Documented single-host/Redis topology or verified HA path | Unit/multi-instance/soak evidence |
| Observability/security | Redacted logs, audit, local security checks | Verified operational runbooks and independent assessment | Logs/runbook evidence, pentest report |
| Packaging/release | Tauri/VSCode sources; no release artifacts | Verified platform packages and approved release | Build logs, checksums, approval, rollback test |

## 5. Non-goals and explicit non-claims

- No silent fallback to paid providers, no hidden telemetry, no credential leakage, no fabricated provider availability or benchmark wins.
- No claim of OS sandboxing, production penetration-test certification, PostgreSQL runtime support, high-availability Redis, or multi-tenant SaaS readiness without evidence.
- No automatic deployment, publishing, tagging, commit, or release without explicit user authorization.
- No wholesale deletion of legacy Studio, historical gate/acceptance documents, tests, or user data during cleanup.

## 6. Target completion criteria

The architecture is considered production-ready only when all of the following are recorded with commands, artifacts, and limits:

1. Required local and CI quality gates are green on the release candidate.
2. P11/P12/P13 acceptance evidence is reconciled with all external blockers clearly labelled.
3. Security review, execution-isolation decision, backup/restore drill, and operational runbooks are complete for the declared deployment scope.
4. Frontend route status is truthful and browser/accessibility gates pass for every shipped route.
5. Release artifacts, version alignment, checksums, rollback steps, and explicit approval exist.
