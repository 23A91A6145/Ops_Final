# P09 review gate

- **Date:** 2026-12-18
- **Scope:** Agent approval/recoverability hardening (latest prompt label P11 → existing roadmap P09)
- **Result:** **ACCEPTED locally** (2026-12-18). P10 may begin only after explicit acknowledgment.
- **Release state:** No commit, tag, push, deploy, or published artifact was created.

## Gate evidence

| Check | Command | Result |
|---|---|---|
| Python tests | `.venv/bin/pytest -o addopts="" -q` | **347 passed** |
| P09 tests | `.venv/bin/pytest -o addopts="" -q tests/unit/test_p09_agent_hardening.py` | **12 passed** |
| Python lint | `.venv/bin/ruff check .` | pass |
| Python format | `.venv/bin/ruff format --check .` | pass (401 files formatted) |
| Python types | `.venv/bin/mypy src/ops` | pass (128 source files) |
| Web types | `npm run typecheck` | pass |
| Web lint | `npm run lint` | pass |
| Web tests | `npm run test` | **29 passed** (6 files) |
| Web build | `npm run build:web` | pass |
| Browser/a11y smoke | `npm run test:a11y` with mock gateway on `127.0.0.1:8787` | **46 page/width combos**, 0 axe violations, 0 horizontal overflow |
| Legacy Studio | `node --test web/studio/tests/*.test.js` | **28 passed** |
| VS Code extension | `(cd extensions/vscode && npm test)` | **6 passed** |
| Docs site | `.venv/bin/python scripts/build_docs_site.py` | 34 pages built |
| Dependency audit | `npm audit --omit=dev --audit-level=high` | **0 vulnerabilities** |

Axe/overflow report: `build/a11y/report.json`.

## Implemented

- **Persistent approval records** (`src/ops/agents/approvals.py`): `ApprovalStore`, `ApprovalRecord`,
  `ApprovalError`, `ApprovalConflict`, and `ApprovalNotFound`; records are SQLite-backed and
  workspace/session scoped.
- **Orchestrator approval state machine** (`src/ops/agents/orchestrator.py`):
  - New `AWAITING_APPROVAL` state.
  - `OrchestratorRun` now carries `task_id`, `approvals`, and `pending_approval`.
  - `run(..., task_id=)`; checkpoints store `task_id`.
  - Staged action application: pending actions are held until approval when the step is high-risk,
    the reviewer flags risk, or the diff contains risky keywords.
  - On resume: pending stays idempotent; approve re-previews the staged diff and applies it only
    if the workspace diff still matches the recorded diff and `diff_sha256`; reject blocks the
    run without applying it; drift blocks with
    `approved diff no longer matches the workspace; re-plan required`.
- **Gateway endpoints** (`src/ops/gateway/routes.py`):
  - `POST /v1/ops/agents/run` accepts `task`, optional `project_root`, `session_id`, `task_id`,
    and `verify`.
  - `GET /v1/ops/approvals?session_id=...&state=...`
  - `GET /v1/ops/approvals/{approval_id}`
  - `POST /v1/ops/approvals/{approval_id}/decision`
  - Decision responses include the updated record and `resume_required: true` for both `approved`
    and `rejected`, because resume is required to finalize either terminal state.
- **Typed API and dashboard** (`src/ops/gateway/api_v1.py`, `src/ops/gateway/studio.py`):
  - `/api/v1/approvals` exposes approval records.
  - Studio dashboard includes pending approvals.
- **React `/mission` page** (`apps/web/src/pages/MissionPage.tsx`):
  - Run form with task, project root, and verify toggle.
  - Load session, resume, and cancel controls.
  - Pending approval inbox with staged diff inspection, optional decision note, Approve & resume,
    and Reject.
  - Run plan, steps/diffs/verification, checkpoints, and trace events.
- **Contracts/SDK** (`packages/contracts/src/index.ts`, `packages/sdk/src/index.ts`):
  - New types: `AgentPlan`, `AgentStepRecord`, `AgentEventRecord`, `AgentRunResponse`,
    `ApprovalState`, `ApprovalRecord`, `ApprovalDecisionRequest`, `ApprovalDecisionResponse`.
  - New SDK methods: `agentEvents(sessionId)`, `approvals(params?)`, `approval(approvalId)`,
    `decideApproval(approvalId, payload)`.
  - `runAgent` and `resumeRun` return `AgentRunResponse`; `checkpoints` exposes `session_id`.
- **Legacy Studio approval inbox** (`web/studio/{state,views,app,styles.css}`): pending approvals,
  diff inspection, and approve/reject actions wired to the gateway.

## Verified invariants

- High-risk staged changes do not write to disk until approval.
- Pending-approval resume is idempotent and does not create duplicate approval records.
- Approving re-applies the recorded diff only when the workspace still matches; drift blocks.
- Rejecting blocks the run without applying the diff.
- Model actions cannot widen step permissions; step permissions are fixed to
  `READ_FILES`, `WRITE_FILES`, and `CALL_MODEL`.
- Checkpoints store `task_id`; typed run responses include `task_id`.
- Approval decision conflicts return `409`; invalid decisions return `422`; missing approvals
  return `404`.
- React tests verify the full flow: run → approval inbox → decision with CSRF → resume → done,
  and the reject flow → blocked run.

## Docs updated

`docs/guides/agents.md`, `docs/api/reference.md`, `docs/product/{feature-matrix,route-parity,roadmap,user-stories}.md`,
`PROJECT_STATUS.md`, `REMAINING_WORK.md`, `CURRENT_STATE_AUDIT.md`, and `docs/progress/*`.

## Limitations

- Live external provider smoke/comparison with real credentials remains pending and is not claimed.
- PostgreSQL is unverified; SQLite is the only verified runtime.
- Full browser E2E is not part of this gate; route-level vitest, production build, and axe a11y checks were run.
- Circuit breaker state is in memory and resets on gateway restart.
- Measured Router Lab comparisons record one tiny gateway run per model, not a statistical benchmark suite.
