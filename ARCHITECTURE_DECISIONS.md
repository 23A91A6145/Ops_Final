# Architecture Decisions

- **Date:** 2026-12-21
- **Context:** Redevelopment audit and Phase 0–1 work on `/home/cherry/Ops/ops`
- **Status:** Living record; decisions describe implemented behavior unless marked proposed.

## AD-01 — Local-first modular monolith with loopback defaults

- **Decision:** Keep the FastAPI gateway, CLI, domain modules, and React frontend in one repository and one locally managed service. Default bind is `127.0.0.1`; non-loopback requires `server.password` and host/origin checks.
- **Why:** OPS is a local control layer for coding agents; a single managed process keeps onboarding, auth, SQLite state, and debugging predictable.
- **Consequences:** No distributed service boundaries; remote exposure remains an explicit opt-in with documented limits (`SECURITY_REVIEW.md`).

## AD-02 — Preserve both frontends during migration

- **Decision:** Keep classic Studio at `/app` and React at `/next`; React is the primary product surface but classic Studio is not removed while feature depth (for example full guarded editor access) is still used.
- **Why:** Avoid breaking existing users/tests and avoid claiming parity that does not exist.
- **Consequences:** Shared contracts/SDK in `packages/*` reduce drift; target navigation consolidation is Phase 2, with no fake pages or hidden actions.

## AD-03 — SQLite domain stores with partial Alembic; PostgreSQL is migration-smoke only

- **Decision:** Runtime persistence uses SQLite stores under `.ops/` (auth, ops, data hub, memory, workflows, index, etc.), with `.ops` treated as user data. Alembic versions a subset of schema changes; PostgreSQL runtime is not supported.
- **Why:** Local-first operation needs no external database; destructive migration or DB recreation is prohibited.
- **Consequences:** Backups preserve `.ops/`; Phase 0 backup exists at `/home/cherry/ops-backups/ops-phase0-20261221T043648Z.tar.gz`. PostgreSQL checks are migration smoke only and must not be described as runtime support.

## AD-04 — Provider adapters are capability-declared and fail closed

- **Decision:** Use a common `Provider` protocol, a deterministic `MockProvider`, and a generic `OpenAICompatibleProvider`. All configured external/local providers are explicit config entries with SSRF-safe URL validation, explicit capability flags, and no silent capability degradation.
- **Why:** One tested adapter covers OpenAI-compatible endpoints; explicit flags prevent unsupported tools/vision/JSON requests from being sent or silently downgraded.
- **Consequences:** Provider entries in `ops.yaml.example` are configuration declarations, not proof of live quality. Native/dedicated adapters or live smoke require credentials and future work (see `PROVIDER_SUPPORT_MATRIX.md`).

## AD-05 — Keys live outside the repo and outside SQLite

- **Decision:** Provider keys use OS keyring first, then an encrypted fallback store under `.ops/keys`; keys are never logged, returned, or written to auth/ops SQLite. Tests use mock providers only.
- **Why:** Local-first must not leak secrets into database exports, logs, or git.
- **Consequences:** Operators must add keys locally; missing keys surface as configuration/test failures rather than fake live health.

## AD-06 — Quota-aware routing must be explainable

- **Decision:** Every routing decision passes through policy filtering (mode, local-only, free-only, paid consent, privacy/no-training, tools/context, pins, quota/expiry, circuit state) then scoring/prior/bandit/predictor contributions; decisions emit an explain record.
- **Why:** Quota-aware optimization is the defining feature; unexplained model choice is not acceptable.
- **Consequences:** Synthetic/replay benchmarks inform priors only; the system does not claim superiority over the best single model. See `MODEL_ROUTING_DESIGN.md`.

## AD-07 — Agent execution is bounded, approval-gated, and not a sandbox

- **Decision:** Agent runs are bounded/checkpointed/resumable/cancellable; high-risk or paid actions pause at approval; file/workspace/terminal/git tools are rooted and allow-listed through the verifier runner.
- **Why:** Safe local assistance requires explicit consent and recovery.
- **Consequences:** Allow-listing is not OS-level isolation; no sandbox claim is made. External sandbox/pentest validation remains blocked/not supported.

## AD-08 — Startup/config reliability via explicit scripts

- **Decision:** Commit example configs only; seed missing local `ops.yaml`, `limits.yaml`, and `provider_training.yaml` from examples with `scripts/ensure-local-config.sh` without overwriting. `npm run dev` starts/health-checks the managed mock gateway and Vite; `npm run dev:web` warns clearly if the gateway is unreachable; `npm run health` probes gateway, version, built app, and Vite; `npm run open` builds and launches. Vite proxy errors print one actionable message.
- **Why:** Fresh checkouts previously lacked gitignored local configs and produced confusing startup failures (`ECONNREFUSED`, `ConfigError`).
- **Consequences:** Local config files are still gitignored; startup scripts are covered by `tests/unit/test_startup_lifecycle.py`. Error handler does not mask an unavailable gateway; it explains the fix.

## AD-09 — No new framework or dependency without a stated need

- **Decision:** Reuse existing FastAPI/Pydantic/SQLite/React/Vite/Vitest/Playwright stack. Phase 0–1 added only shell scripts, package scripts, tests, and a Vite proxy handler; no dependencies were added.
- **Why:** Preserve compatibility, auditability, and existing user work.
- **Consequences:** Cleanup is limited to regenerable caches/temp artifacts; no source, data, or historical docs deleted.

## AD-10 — Honest release boundary

- **Decision:** No commit/tag/push/publish/deploy without explicit approval. Status reports distinguish local verification from external validation.
- **Why:** The working tree contains uncommitted user work and external blockers remain real.
- **Consequences:** `IMPLEMENTATION_STATUS.md`, `FINAL_ACCEPTANCE_REPORT.md`, and `TESTING_AND_QUALITY_REPORT.md` list exact commands and blockers; real-provider keys, CI execution, staging deploy, PostgreSQL runtime, OS sandbox, and desktop packaging are not claimed.

## AD-11 — Workspace edits use digest-checked optimistic concurrency

- **Decision:** `write`, `replace_in_file`, and `remove` accept an optional `expected_sha256`; when supplied, the current file digest (or absence) is checked immediately before modification and a `WorkspaceConflictError` maps to HTTP `409 workspace_conflict`. Missing hashes remain valid for callers that intentionally skip the guard; malformed non-empty digests are rejected.
- **Why:** Model-driven and staged edits can be separated from preview/apply by time or approvals; silently clobbering a concurrent edit is unsafe.
- **Consequences:** Coding actions may carry `expected_sha256` (read_file reports the digest); staged approval payloads keep the same shape so re-staging still matches. The gateway's existing write/upload/delete contracts and React save/delete calls already thread the digest; no replace endpoint exists, so no new API contract was required.

## AD-12 — Agent trace events are persisted with workspace scope

- **Decision:** `AgentEventStore` writes redacted events to the shared SQLite database (`agent_events` table, idempotent runtime creation, matching the approvals/workspace-history pattern); no new Alembic revision was added because those peer stores are runtime-managed. `GatewayState.build_orchestrator` subscribes a failure-tolerant listener that persists each emitted event with the run's workspace/user scope. Event reads filter by workspace and session; persistence failures are logged and never break a run.
- **Why:** Approval/checkpoint state survived restarts while trace activity did not, leaving empty activity in Mission/Agents after a restart.
- **Consequences:** `/v1/ops/agents/{session}/events`, `/v1/ops/events`, and the dashboard read persisted events first with in-memory fallback for live runs; RBAC/CSRF and workspace isolation are unchanged. Only redacted event fields are stored.

## AD-13 — Research data fetcher fails closed on SSRF, redirects, and unbounded bodies

- **Decision:** `HttpFetcher` in `src/ops/hub/fetch.py` allows only `http`/`https` without embedded credentials, disables redirects by default (validating every hop when opted in), checks hostnames and all DNS-resolved IPs (including IPv4-mapped IPv6) for global routability, performs a best-effort connected-peer IP check against DNS rebinding, streams bodies with a strict `max_bytes` cap and monotonic deadline, stores genuine `ETag`/`Last-Modified` headers in a bounded TTL/LRU sidecar cache, and strips/redacts sensitive headers and tokens.
- **Why:** Data Hub ingestion may fetch external documentation/feeds in future milestones; the previous `follow_redirects=True` + unbounded `response.content` + synthetic ETag implementation was unsafe.
- **Consequences:** Verified deterministically via `httpx.MockTransport` and an injected DNS resolver (`tests/unit/test_hub_fetcher.py`). Because `httpx` dials by hostname without a custom pinning socket dialer, residual pre-read TCP handshake risk against DNS rebinding remains documented in `SECURITY_REVIEW.md`.

## AD-14 — Data Hub catalog APIs are read-only and explicitly global-scoped

- **Decision:** Expose `GET /v1/ops/hub/{sources,stale,provenance/{model:path},runs}` as read-only, auth-required endpoints (accessible to `viewer` and above, zero mutations) returning `"scope": "global_catalog"` in every response envelope with bounded pagination (`limit` 1–200, `offset >= 0`).
- **Why:** `data_hub/schema.sql` has no `workspace_id` column — sources, snapshots, datums, benchmarks, and ingestion runs are shared reference metadata, not tenant-isolated records. Labeling them `"global_catalog"` avoids falsely claiming workspace isolation.
- **Consequences:** Contracts/SDK (`hubSources`, `hubStale`, `hubProvenance`, `hubRuns`) and `ResearchPage`/`BenchmarksPage` clearly distinguish imported global catalog data from locally measured Router Lab comparisons and workspace-scoped records.

## AD-15 — Defer workspace-scoped research history persistence

- **Decision:** Keep `POST /v1/ops/research` stateless in Phase 7 Milestone 3 rather than adding a new workspace-scoped research history table now.
- **Why:** The endpoint currently performs allow-listed documentation retrieval and returns sanitized snippets without persisting user queries or fetched text. Persisting history introduces retention/deletion controls, query redaction, and migration scope outside Milestone 3's data-quality focus.
- **Consequences:** Future research-history work must enforce `workspace_id` isolation, RBAC, secret/prompt redaction (avoiding raw prompt storage), pagination, retention limits, and restart-persistence tests.

## AD-16 — Application-level hardening without claiming OS sandboxing

- **Decision:** Harden `MemoryRateLimiter` (expired-key pruning + bounded `max_keys`), `SecretStore` (atomic `0o600` writes), and `Verifier` (`--flag=path` traversal validation + per-run `TMPDIR`) immediately, while explicitly keeping Phase 8 status as `PARTIAL` until OS-level isolation (`bwrap`/namespace/container runner) is implemented and integration-tested.
- **Why:** Host tools (`bwrap`, `unshare`, `docker`) exist locally, but wiring an unverified sandbox wrapper into the verifier without CI/container compatibility testing risks breaking local operation or creating false security confidence.
- **Consequences:** All application-layer protections are regression-tested (`tests/unit/test_phase8_security.py`), while untrusted code execution remains explicitly unsupported and undocumented as sandboxed.

## AD-17 — Fail-closed bubblewrap sandbox by default for `Verifier.run` and hook-free `GitWorkspace`

- **Decision:** `VerifierConfig` now defaults to `sandbox_required: true` and `allow_network: false`. `Verifier.run` enforces a central `ExecutionPolicy` (`src/ops/verifier/sandbox.py`), runs inside `bwrap` with POSIX `rlimit` guards (`RLIMIT_CPU`, `RLIMIT_FSIZE`, `RLIMIT_NOFILE`), binds `sys.prefix` / `sys.base_prefix` read-only for `.venv` support, supports `workspace_access="rw" | "ro"`, and **fails closed** (`sandbox_status="unavailable"`, zero silent fallback) when `bwrap` namespaces are unavailable. `GitWorkspace._run` passes `-c core.hooksPath=/dev/null -c core.fsmonitor=false` with `GIT_CONFIG_NOSYSTEM=1` so untrusted repo hooks cannot execute outside the sandbox.
- **Why:** All untrusted command execution (verifier checks and `/v1/ops/workspace/terminal`) must be isolated by default rather than relying on allow-listing alone.
- **Consequences:** Full Python suite passes on the real host kernel (**523 passed, 1 skipped, 84.53% coverage**). Trusted internal operations (`service.py`, `version_info.py`, `cli/main.py` version check, `bwrap` probe) remain outside the sandbox and are documented separately. Nested containers without user namespaces fail closed instead of executing unsandboxed.

## Open decisions (require user input/approval)

1. Which real providers/keys to validate live, and whether paid calls are authorized.
2. Release target and approval for commit/tag/push/publish/deploy.
3. Whether to invest in native provider adapters versus maintaining the generic OpenAI-compatible adapter.
4. Whether to consolidate navigation in React only, retire classic `/app`, or keep both long-term.
5. Production database/isolation architecture (PostgreSQL runtime, OS sandbox) and external security testing scope.
