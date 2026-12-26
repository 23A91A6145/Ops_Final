# P12 Gate — SDLC workflows (local)

> **Post-gate note (2026-12-20):** ACCEPTED locally; see `docs/release/P12_ACCEPTANCE_REPORT.md`. Pending-review/pending-gate statements below describe the original gate snapshot. Latest full local run: 399 passed / 1 skipped, 84.82% coverage, ruff 455 files, mypy 141 source files, web 39 passed; GitHub Actions not executed.

**Date:** 2026-12-19

## Scope

Latest prompt P12 / roadmap P12: persisted SDLC workflow boards with task/roadmap state, research fact/assumption citations, explicit approval gates, and a planning-only release-readiness check. No deployment, publish, tag, or push is performed.

## Implemented

- `src/ops/workflows/store.py`: workspace-scoped SQLite workflow store (`workflows.db` next to configured SQLite storage, or under `storage.memory` for `:memory:`) with redaction, bounded limits (`max_tasks`, `max_citations`, `max_gates`), fact citation validation (http/https URL + excerpt), gate conflict handling (`approve`/`reject` on pending only), and scoped delete/snapshot.
- `src/ops/workflows/release.py`: planning-only release readiness (`deployment_executed: false`, `mode: planning_config_check_only`) with blockers and config checks (`bind_security`, `local_token_delivery_disabled`, `auth_enabled`).
- `src/ops/config.py`: `WorkflowsConfig`; `src/ops/gateway/state.py`: initializes `WorkflowStore` from storage config.
- `src/ops/gateway/workflow_routes.py` + `src/ops/gateway/app.py`: workspace-scoped, CSRF-protected workflow APIs with audit actions `workflow.create/status/delete/task.add/task.update/citation.add/gate.add/gate.decide`.
- `packages/contracts/src/index.ts`, `packages/sdk/src/index.ts`: workflow route/types and typed SDK methods.
- React `/workflows` (`apps/web/src/pages/WorkflowsPage.tsx`), nav/query/route wiring, and Vitest coverage (`apps/web/src/test/p12-workflows.test.tsx` + route/SDK tests).
- Classic Studio `#/workflows` (`web/studio/views.js`, `state.js`, `app.js`, `api.js`, `styles.css`, tests) with create/list/detail, task status updates, citation/gate forms, readiness panel, and delete confirmation.
- `scripts/a11y_check.mjs` includes `/workflows`.
- Docs updated: `docs/product/route-parity.md`, `docs/product/feature-matrix.md`, `docs/product/roadmap.md`, `docs/guides/studio.md`, `docs/api/reference.md`, `REMAINING_WORK.md`.

## Verification

Passed locally:

- `.venv/bin/pytest -o addopts="" -q tests/unit/test_p12_workflows.py` → 3 passed (includes file-backed store reopen/persistence proof)
- `.venv/bin/pytest -o addopts="" -q` → 366 passed
- `.venv/bin/ruff check .`
- `.venv/bin/ruff format --check .`
- `.venv/bin/mypy src/ops`
- `npm --prefix apps/web run typecheck && npm --prefix apps/web run lint && npm --prefix apps/web run test -- --run && npm --prefix apps/web run build` (35 web tests passed)
- `node --test web/studio/tests/*.test.js` (31 passed)
- `npm --prefix extensions/vscode test` (6 passed)
- `.venv/bin/python scripts/build_docs_site.py` (34 pages)
- `npm audit --omit=dev --audit-level=high` (0 vulnerabilities)
- `npm run test:a11y` (54 page/width combinations, 0 accessibility violations, 0 horizontal overflow)

## Limits / not claimed

- P11 and P12 both remain pending explicit user review/acceptance in this working tree.
- Release readiness is planning/config-check only; it does not deploy, publish, tag, or push.
- No live external provider smoke/comparison with operator credentials.
- PostgreSQL runtime/migrations not verified (`psycopg` unavailable).
- Provider-backed embedding quality remains unverified.
- No CI browser E2E / coverage gate / OWASP LLM mapping gate.

No commit, tag, push, deploy, or published artifact was created.
