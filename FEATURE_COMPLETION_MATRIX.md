# Feature completion matrix — OPS Studio

- **Date:** 2026-12-20
- **Legend:** `IMPLEMENTED_AND_VERIFIED` · `IMPLEMENTED_BUT_UNVERIFIED` · `PARTIALLY_IMPLEMENTED` · `NOT_IMPLEMENTED` · `BLOCKED`.
- **Phase map:** latest prompt P09 providers/model registry corresponds to existing roadmap P07. Existing gate files remain the evidence of record.

| Product capability | Status | Evidence / limit |
|---|---|---|
| Local OpenAI-compatible gateway | IMPLEMENTED_AND_VERIFIED | `src/ops/gateway/app.py`, `routes.py`; API tests pass. |
| Classic Studio web UI | IMPLEMENTED_AND_VERIFIED | `web/studio/*`; 31 Studio tests pass (2026-12-20). |
| React shell at `/next` | IMPLEMENTED_AND_VERIFIED | P04 gate closed: grouped nav, breadcrumbs, notifications, user menu, resizable panels, palette, Monaco. All documented routes service-backed as of 2026-12-20 (including `/models`, `/planner`, `/insights`, `/extensions`, `/projects`, server settings/account export in `/settings`, and persisted task board in `/mission`); classic Studio remains fallback. |
| Shared design tokens | IMPLEMENTED_AND_VERIFIED | `packages/shared/src/theme.ts`, Tailwind config, token tests. |
| Theme/accent/density/motion | IMPLEMENTED_AND_VERIFIED | `lib/theme.tsx`, appearance storage, styles. |
| Command palette + shortcut | IMPLEMENTED_AND_VERIFIED | `CommandPalette.tsx`, command registry, tests. |
| Monaco lazy editor | IMPLEMENTED_AND_VERIFIED | `SessionPage.tsx`, `MonacoEditor.tsx`, local workers. |
| Monaco real file editing/save | IMPLEMENTED_AND_VERIFIED | Guarded workspace API, React Workspace tab with Monaco/search/diagnostics/save/rollback, and classic workspace editor. |
| Responsive/overflow/a11y runner | IMPLEMENTED_AND_VERIFIED | 58 authenticated page/width combinations, 0 axe violations, 0 overflow (2026-12-20). |
| Auth registration/login/logout | IMPLEMENTED_AND_VERIFIED | P05 gate regression tests; CSRF + session auth; isolated live auth journey 15/15. |
| Password hashing | IMPLEMENTED_AND_VERIFIED | PBKDF2-HMAC-SHA256, random salt, constant-time compare. |
| Password recovery/reset | IMPLEMENTED_AND_VERIFIED | No unauthenticated token exposure; local loopback recovery via CLI; atomic reset path tested. |
| Session expiry/revocation | IMPLEMENTED_AND_VERIFIED | Hashed token storage, expiry cleanup, logout/reset revocation tests. |
| RBAC/workspace ownership | IMPLEMENTED_AND_VERIFIED | Viewer write/search 403 tests, owner protection, workspace-scoped controls. |
| Cross-user/workspace isolation | IMPLEMENTED_AND_VERIFIED | Audited API/studio paths are workspace-scoped (including file roots, gate/consent, reports/SSE, memory/decisions, resume); not a multi-tenant SaaS claim. |
| Multi-agent orchestration | IMPLEMENTED_BUT_UNVERIFIED | `src/ops/agents/*`, checkpoints and orchestrator tests; no full browser E2E. |
| Specialized agents | IMPLEMENTED_BUT_UNVERIFIED | Planner/coder/reviewer/researcher/monitor/worker modules; selective dispatch not benchmarked. |
| Provider adapters | IMPLEMENTED_BUT_UNVERIFIED | OpenAI-compatible/mock adapters have fixture contract tests, capability checks, SSRF validation, redaction, and credential-gated `scripts/live_provider_smoke.py`; live smoke still blocked by credentials. |
| Provider capability detection | IMPLEMENTED_AND_VERIFIED | Explicit chat/stream/tools/json/vision/embeddings/long_context/reasoning/discovery/health flags; unsupported requests rejected before network. |
| Model registry with live availability | PARTIALLY_IMPLEMENTED | Local catalog plus explicit live model-list probe endpoint; no live verified availability dashboard. |
| Adaptive routing/explanations | IMPLEMENTED_AND_VERIFIED | Router/quota/explain tests pass. |
| Benchmark history | PARTIALLY_IMPLEMENTED | Synthetic eval/replay exists; no live benchmark history. |
| Quota tracking/forecast | IMPLEMENTED_AND_VERIFIED | Quota modules and tests pass. |
| Free-only/local-only modes | IMPLEMENTED_BUT_UNVERIFIED | Gate/privacy logic exists; live provider terms not verified. |
| Cost/privacy gates | IMPLEMENTED_AND_VERIFIED | Gate modules and tests pass. |
| Project/repository management UI | IMPLEMENTED_AND_VERIFIED | Backend profile/tools + `/api/v1/projects` and React `/projects` (create/import/overview/settings/archive/restore/delete with file preservation); workspace project-root isolation regression test covers non-default workspaces; no classic Studio Projects parity or member/analytics depth. |
| Git status/diff/stage/commit | IMPLEMENTED_AND_VERIFIED | Git tools/API, status/diff/stage/commit, clone/branch import, and approval-gated destructive/remote operations. |
| Terminal with approvals | IMPLEMENTED_AND_VERIFIED | Allow-listed, timeout/output-capped terminal API and UI with audit; not a secure sandbox. |
| Checkpoint/resume/cancel | IMPLEMENTED_BUT_UNVERIFIED | Checkpoint/orchestrator tests exist; approval/recoverability hardening remains. |
| Persistent memory | IMPLEMENTED_AND_VERIFIED | Per-user/workspace/project memory store and APIs, trust labels, redaction, policy rejection, retention, clear/delete, React `/memory` and classic Studio view; P11 accepted locally. |
| Repository indexing/symbol search | IMPLEMENTED_AND_VERIFIED | Scoped FTS5 index with ignore/secret/hidden/exclude-rule filtering, legacy migration, scoped stats/delete, API/UI build and search; P11 accepted locally. |
| SDLC workflow boards / approvals | IMPLEMENTED_AND_VERIFIED | Persisted workflow store/API for tasks, fact/assumption citations, approval gates, and planning-only release-readiness; React/Studio parity; P12 accepted locally. No deploy/publish/tag/push. |
| Embeddings | IMPLEMENTED_AND_VERIFIED locally | Opt-in deterministic local hash embeddings and provider-backed embedding build/search (mock-tested) with service/model metadata; live provider embedding quality unverified. |
| Mission Control/task board | IMPLEMENTED_AND_VERIFIED | Task API/planner plus React `/mission` persisted "Task board" card listing workspace tasks and loading a selected task/project root into the run form (`apps/web/src/test/p09-mission.test.tsx`). |
| Approval UX | IMPLEMENTED_AND_VERIFIED | Persistent approval records, decision endpoints, React `/mission` inbox, and classic Studio approval inbox (P09). |
| Audit events | IMPLEMENTED_AND_VERIFIED | Auth/member events scoped by workspace; durable deletion event preserved. |
| Database migrations | IMPLEMENTED_AND_VERIFIED | Alembic SQLite upgrade/downgrade round trip, CLI, and 16 P06 tests pass; Postgres execution unverified. |
| PostgreSQL runtime | BLOCKED | Compose/docs exist; app not wired to Postgres; no credentials/host. |
| Typed `/api/v1` façade | IMPLEMENTED_AND_VERIFIED | Pagination/filter/sort/problem+json, workspace-scoped reads, and bounded run-creation/approval mutations with `Idempotency-Key` replay/conflict tests; full repository cutover pending. |
| Backup/recovery command | IMPLEMENTED_AND_VERIFIED | SQLite `ops db backup/integrity-check/restore` drilled locally; scheduled automation and Postgres restore pending. |
| Browser E2E CI | IMPLEMENTED_AND_VERIFIED locally | CDP smoke (12 steps) plus Playwright smoke pass locally; Playwright CI job added; GitHub Actions not executed. |
| Startup/dev lifecycle | IMPLEMENTED_AND_VERIFIED | Root `npm run dev` -> `scripts/dev.sh`; actionable missing-config error; `ops restart` preserves host/port/mock; unmanaged healthy gateway detected; regression tests in `tests/unit/test_startup_lifecycle.py`. |
| Isolated full application lifecycle | IMPLEMENTED_AND_VERIFIED locally | `scripts/live_lifecycle_acceptance.py` passes 25/25 checks on a disposable gateway + local stub provider (approval/resume, rollback, memory/workflows, account export, auth reset, restart persistence); real external provider credentials/quality unverified. |
| Coverage gate | IMPLEMENTED_AND_VERIFIED locally | Backend `84.18%` vs `80%` threshold (2026-12-21 stabilization); web coverage `66.69%` statements; CI jobs configured; Actions not executed. |
| Inbound/Redis rate limiting | IMPLEMENTED_AND_VERIFIED locally | Memory + Redis backends; auth/body-size P0 regressions; real two-instance proof `200:4`, `429:8`; production HA/TLS/LB unverified. |
| Real multi-instance performance evidence | IMPLEMENTED_AND_VERIFIED locally | CPU/RSS sampling in `build/load/rate_limit_multi_instance.json`; bounded local sample only. |
| Desktop Tauri source | IMPLEMENTED_BUT_UNVERIFIED | Source exists; native build blocked by GTK/WebKit libraries. |
| Desktop Linux/Windows/macOS packages | BLOCKED | No runners/artifacts/signing. |
| VS Code extension | IMPLEMENTED_BUT_UNVERIFIED | Source + 6 tests + package script; webview live run unverified. |
| Release tag/artifacts/checksums | NOT_IMPLEMENTED | No tag/publish from this tree. |
| Installation/user/developer/API docs | PARTIALLY_IMPLEMENTED | Core docs current; some older docs still contain stale claims. |
| Account deletion | IMPLEMENTED_AND_VERIFIED | Deletes scoped data/sessions while preserving deletion audit evidence. |
| Data export | IMPLEMENTED_AND_VERIFIED | `GET /v1/ops/account/export` returns schema `ops.account-export.v1` with account, preferences, workspace-scoped projects (including archived), tasks, memory entries, workflow snapshots, and redaction list; session-scoped, excludes password hashes/tokens/API keys/other workspaces; contracts/SDK + React `/settings` download + `tests/unit/test_account_export.py` + lifecycle `15_account_export`. |
| Server settings UI | IMPLEMENTED_AND_VERIFIED | React `/settings` saves server mode (`free_only`/`ask_before_paid`/`paid_allowed`), daily cap, private patterns, and telemetry opt-in via CSRF-protected `PUT /v1/ops/studio/settings` (`p07-p14-pages.test.tsx`). |
| Extension/provider plugin ecosystem | NOT_IMPLEMENTED | `/extensions` documents planned surfaces and client configs; VS Code/Desktop source shells exist; no plugin runtime. |
| MCP support | NOT_IMPLEMENTED | Not found in audited source. |
