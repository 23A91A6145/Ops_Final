# P12 Acceptance Report (SDLC Workflows)

Date: 2026-12-19  
Decision: **ACCEPTED (local evidence-based)** with explicit limits.

> **Latest verification note (2026-12-19, after Phase A):** full local run `387 passed, 1 skipped`, `84.66%` coverage; ruff/format 450 files; mypy 139 source files; web 35 tests passed. The 385 counts below were this acceptance pass's snapshot. External limits are unchanged.

## Criteria and evidence

| Criterion | Result | Evidence |
|---|---|---|
| Persistent workflow create/list/get/delete | PASS | `src/ops/workflows/store.py`, `src/ops/gateway/workflow_routes.py`, `tests/unit/test_p12_workflows.py`, e2e |
| Tasks with status/priority/risk/stage/estimate | PASS | store/routes/contracts/React/Studio; P12 tests |
| Research citations: facts require source URL; assumptions labeled | PASS | `WorkflowStore.add_citation` validation; `test_p12_workflows.py`; prior e2e 422 negative |
| Approval gates + approve/reject decisions + conflict | PASS | store/routes/UI; P13 regression 409 conflict; e2e |
| Release-readiness planning/config-check only | PASS | `src/ops/workflows/release.py` returns `deployment_executed:false`, `mode:planning_config_check_only`; e2e |
| Role/CSRF/workspace isolation | PASS | route guards; `tests/unit/test_p13_security_regressions.py` |
| Restart persistence | PASS | P13 restart-persistence regression (file-backed store via GatewayState) |
| React `/workflows` integration | PASS | `apps/web/src/pages/WorkflowsPage.tsx`, `apps/web/src/lib/api.ts`, `apps/web/src/test/p12-workflows.test.tsx`; web typecheck/test/build pass |
| Classic Studio workflows parity | PASS | `web/studio/app.js`, `views.js`, `api.js`, `styles.css`; studio tests pass; Playwright classic workflow flow passed locally |
| Contracts/SDK parity | PASS (type-level) | `packages/contracts/src/index.ts`, `packages/sdk/src/index.ts`; web typecheck/build pass |
| Backend formatting/verification | PASS | `ruff check .`, `ruff format --check .`, `mypy src/ops`, `pytest -o addopts="" -q` (385 passed) |

## Commands (this session)
- `.venv/bin/pytest -o addopts="" -q` → 385 passed
- `.venv/bin/ruff check .` → pass
- `.venv/bin/ruff format --check .` → pass
- `.venv/bin/mypy src/ops` → pass
- `npm --prefix apps/web run typecheck && npm --prefix apps/web run test -- --run && npm --prefix apps/web run build` → pass (35 tests)
- `node --test web/studio/tests/*.test.js` → 31 passed

## Limits
- No live provider credential smoke.
- Playwright passed locally with system Chrome; GitHub Actions execution not verified.
- Release readiness is planning-only; no deploy/publish/tag/push.
- PostgreSQL runtime not supported.
