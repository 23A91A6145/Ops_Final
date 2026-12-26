# Completed features (verified locally)

> **Historical progress list.** Current verified feature/status inventory: `docs/architecture/current-state.md` and `docs/product/route-parity.md`.

- Gateway: OpenAI-compatible chat/models, `/v1/ops/*`, SSE events, CSRF + session auth.
- Studio shell (P04): design tokens, navigation, palette, notifications, user menu, Monaco, a11y checks.
- Auth (P05): signup/login/logout, roles, workspace scoping, verified recovery/reset, deletion audit.
- Database/API (P06): Alembic baseline + target entities, ownership columns on tasks/checkpoints,
  `ops db` CLI, typed `/api/v1` read façade with pagination/filter/sort and problem+json errors.
- Providers (P07, accepted locally 2026-12-18): explicit capability flags with pre-network
  enforcement, `unsupported_capability` error mapping, SSRF-validated provider configuration,
  credential and malformed-JSON error redaction, model-registry capability metadata on
  `/v1/models` and `/api/v1/models`, provider capability metadata on `/api/v1/providers`,
  admin+CSRF live model-list probe separated from config check, and contract tests for both
  adapters. Live external smoke remains pending.
- Agent approval/recoverability (P09, accepted locally 2026-12-18): persistent SQLite approval records, `AWAITING_APPROVAL`, staged apply on approval, reject/drift blocking, task id on runs/checkpoints, gateway approval endpoints, React `/mission` approval inbox, and contracts/SDK approval types. Live external provider smoke remains pending.
- Router/quota (P08, accepted locally 2026-12-18): bounded retries with exponential backoff and
  `Retry-After` handling, per-model circuit breaker, `attempts`/`retries` in explain records and
  chat/stream responses, measured same-task Router Lab compare/log endpoints (digests only, no
  prompt text), React `/quota` + `/router` pages, classic Studio Router Lab comparison/circuit
  panels, and randomized paid/private invariant tests. Live external comparisons remain pending.
- Workspace tools (P10, gate passed locally 2026-12-19): rooted file browse/open/save/search with
  traversal/absolute/binary/secret write rejection, atomic hashed writes and diffs, project
  profile detection including pytest, Monaco workspace tab with tabs/diagnostics/save diff,
  allow-listed terminal with metachar rejection/timeout/output cap/audit, Git
  status/diff/stage/commit, clone URL/branch import, approval-gated destructive/remote Git
  operations, and conflict-checked rollback with audit; classic Studio workspace tabs included.
- Memory/RAG (P11, gate passed locally 2026-12-19): scoped SQLite project memory per workspace/user/absolute root with trusted-user/untrusted-source labels, secret redaction, policy-kind rejection, retention cap, atomic deletion/clear; workspace-scoped session memory listing/deletion; scoped FTS5 index with legacy migration, ignore-rule/hidden/secret/exclude-glob filtering, deterministic opt-in local embeddings, context evidence delimiters; React `/memory` and classic Studio Memory view; poisoning and isolation tests.
- Verification: see `P04_P05_GATE.md`, `P06_GATE.md`, `P07_GATE.md`, `P08_GATE.md`, `P09_GATE.md`, `P10_GATE.md`, and `P11_GATE.md` for exact commands and results.
