# Technical debt — OPS Studio

- **Date:** 2026-12-21 (refreshed for Redevelopment Phase 0–1; prior 2026-12-20 provider/Projects/PostgreSQL pass retained)
- **Purpose:** visible register of debt that affects correctness, maintainability, or release readiness.

## Redevelopment Phase 0–1 notes (2026-12-21)

- Phase 1 added local config seeding (`scripts/ensure-local-config.sh`), dev/health/open script hardening, and Vite proxy diagnostics; local configs stay gitignored and test coverage is in `tests/unit/test_startup_lifecycle.py` (7 tests).
- `ops doctor` reports 6 stale `limits.yaml` `verified_on` dates (openrouter/groq/gemini/nvidia/huggingface/cerebras); refresh from official sources before relying on quota numbers.
- Target navigation/product-surface consolidation (Phase 2), dedicated Research/Benchmarks UI (Phase 7), performance/load validation (Phase 9), and stages beyond local Phase 0–1 remain open per `IMPLEMENTATION_STATUS.md`.

## Correctness / security debt

- Runtime persistence is still spread across domain stores; Alembic versions the schema but `src/ops/store/db.py` remains a placeholder and no unified repository layer exists.
- `/api/v1` exposes read resources plus bounded run-creation and approval-decision mutations with SQLite-backed `Idempotency-Key` replay/conflict handling; runs still map legacy `tasks`, and physical `runs`/`conversations`/`messages` cutover plus remaining façade mutations are pending.
- PostgreSQL runtime is unsupported; only SQLite runtime is verified. `scripts/check_postgres.py` (and CI `postgres` job) verify Alembic migration smoke on PostgreSQL only.
- Studio controls and action history are workspace-scoped and persisted in SQLite (`studio_controls`, `studio_actions`); replay-safe controls (pause/pin/force-switch/unpin) survive restart.
- Medium-severity auth findings from the 2026-12-05 review were closed locally in P06.2; no
  external penetration test or formal exhaustive IDOR audit has been performed.
- Verifier/terminal execution is fail-closed `bwrap` (network off by default, POSIX `rlimit`, isolated `TMPDIR`, read-only system binds) and host-kernel integration-tested; it is not independently audited, and environments without unprivileged user namespaces fail closed rather than running unsandboxed.

## Frontend debt

- All documented React routes are now service-backed, including `/projects`; the unused `ComingSoonPage.tsx` placeholder was removed during the 2026-12-20 cleanup pass.
- Monaco is lazy-loaded with local workers; React guarded file editing lives in `WorkspacePanel.tsx` (tabs, diagnostics, save, rollback), while the `/sessions` scratchpad tab remains browser-local (`ops.scratch.*`). Classic Studio remains a fallback surface.
- Some classic `/app` paths and duplicate styling tokens remain; `/settings` delegates account depth to classic Studio, so full React parity is not claimed.
- Browser/a11y coverage is 58 authenticated route/width combinations (temp gateway signup/onboarding) with 0 violations/overflow; the new page tables include keyboard-focusable scroll regions. Playwright system-Chrome smoke covers all routes including `/projects` and passes locally, but GitHub Actions execution is unverified.

## Backend / data debt

- Provider capability contracts are tested against fixtures/mock transport; live provider data,
  availability, and real-provider smoke remain unverified. Provider-backed embedding adapters are wired into memory index/search (mock-provider tested, with opt-in deterministic local hash embeddings retained); live external embedding quality is unverified.
- Benchmark history is synthetic/replay only.
- Persistent approval records and staged apply exist; high-risk diff UX remains partial.
- Guarded workspace files/search/terminal, git stage/commit, clone/branch import, approval-gated destructive git, and conflict-checked rollback are implemented; they are not an OS sandbox.
- Memory inspection/deletion and poisoning regression tests exist; provider-backed semantic embeddings are implemented and mock-tested; live external embedding quality remains unverified.
- Coverage, npm audit, Playwright, Redis, PostgreSQL migration smoke, docs, VS Code, and package jobs are configured in CI YAML (not yet executed on GitHub Actions).

## Documentation debt

- Root audit, feature matrix, roadmap, and progress docs were refreshed after P06.2; older phase
  docs may still contain historical counts or claims.
- Authoritative verification evidence: `P04_P05_GATE.md`, `P06_GATE.md`, `docs/progress/TEST_RESULTS.md`.
- “Launch-ready” wording must not imply a release tag, published artifacts, live provider validation, or external security certification.

## Release debt

- No commit/tag/artifacts/checksums from this working tree.
- Native desktop build is blocked by host GTK/WebKit libraries.
- Windows/macOS runners and signing are unavailable here.
- SQLite backup/integrity/restore CLI is implemented and drilled locally; scheduled backups and
  PostgreSQL restore remain unverified.
- Clean-machine install and real-provider smoke are not verified.

## Prioritized remediation

1. Live external provider verification and provider-backed embedding quality only with user-provided credentials and explicit approval.
2. Remaining façade mutations, a real repository cutover, and PostgreSQL runtime verification.
3. Complete high-risk diff UX and independent security/pentest verification; extend the local fail-closed `bwrap` sandbox proof to the target deployment environment.
4. Execute CI (including coverage, Playwright, Redis) on GitHub Actions; run staging deploy/rollback and OS native package builds.
5. Reconcile remaining historical docs and perform release engineering only with explicit approval.
