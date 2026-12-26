# P10 review gate

- **Date:** 2026-12-19
- **Scope:** Workspace tools (existing roadmap P10; latest prompt P12/P13 workspace boundary)
- **Result:** **Gate passed locally** (2026-12-19). Awaiting explicit review/acceptance before P11.
- **Release state:** No commit, tag, push, deploy, or published artifact was created.

## Gate evidence

| Check | Command | Result |
|---|---|---|
| Python tests | `.venv/bin/pytest -o addopts="" -q` | **355 passed** |
| P10 tests | `.venv/bin/pytest -o addopts="" -q tests/unit/test_p10_workspace_tools.py` | **8 passed** |
| Python lint | `.venv/bin/ruff check .` | pass |
| Python format | `.venv/bin/ruff format --check .` | pass (405 files formatted) |
| Python types | `.venv/bin/mypy src/ops` | pass (130 source files) |
| Web types | `npm run typecheck` | pass |
| Web lint | `npm run lint` | pass |
| Web tests | `npm run test` | **32 passed** (7 files) |
| Web build | `npm run build:web` | pass |
| Browser/a11y smoke | `npm run test:a11y` | **46 page/width combos**, 0 axe violations, 0 horizontal overflow |
| Legacy Studio | `node --test web/studio/tests/*.test.js` | **29 passed** |
| VS Code extension | `(cd extensions/vscode && npm test)` | **6 passed** |
| Docs site | `.venv/bin/python scripts/build_docs_site.py` | 34 pages built |
| Dependency audit | `npm audit --omit=dev --audit-level=high` | **0 vulnerabilities** |

Axe/overflow report: `build/a11y/report.json`.

## Implemented

- **Guarded workspace primitives** (`src/ops/agents/workspace.py`): rooted path resolution,
  `.gitignore`/ignore-rule handling, binary suffix detection, secret-file write rejection,
  bounded reads/writes/tree/search, atomic writes, SHA-256 hashing, unified diffs, and rollback
  restoration.
- **Project profile** (`src/ops/project/profile.py`): root validation plus language, framework,
  and ignore-file detection, including `pytest` detection from dependencies or `pyproject.toml`.
- **Workspace history and approvals** (`src/ops/agents/workspace_history.py`): SQLite-backed
  `workspace_changes` and `workspace_approval_consumptions`; editor saves are recorded with
  path, action, before/after hashes, and diff; rollback detects later edits (`rollback_conflict`)
  and prevents duplicate rollback (`already_rolled_back`).
- **Git tools** (`src/ops/agents/git_tools.py`): `GitWorkspace`, status, diff, branch listing,
  staging, commit, clone URL validation (no credentials, `https://` or absolute `file://` only),
  clone with branch selection, and guarded operations. Destructive/remote operations (`reset`,
  `clean`, `push`, `pull`) stop for an explicit approval before execution; approvals are bound
  to the operation/args/root and consumed once.
- **Gateway routes** (`src/ops/gateway/workspace_routes.py`):
  - `GET /v1/ops/workspace/root`, `/project`, `/tree`, `/file`, `/changes`
  - `PUT /v1/ops/workspace/file`, `POST /v1/ops/workspace/search`
  - `POST /v1/ops/workspace/rollback`, `/terminal`
  - `GET /v1/ops/workspace/git/status`, `/diff`, `/branches`
  - `POST /v1/ops/workspace/git/stage`, `/commit`, `/clone`, `/operation`
  - All mutations are workspace-scoped and CSRF-protected where applicable; audit records are
    written for saves, rollback, terminal commands, Git mutations, clone, and approval steps.
- **Terminal execution** (`POST /v1/ops/workspace/terminal`): routes through the verifier runner
  with the configured executable allow-list, shell-metacharacter rejection, path-traversal
  checks, timeout, output cap, redaction, and audit.
- **Contracts and SDK** (`packages/contracts/src/index.ts`, `packages/sdk/src/index.ts`): typed
  workspace/project/terminal/Git/rollback interfaces, API paths, and client methods.
- **React Workspace tab** (`apps/web/src/components/WorkspacePanel.tsx`,
  `apps/web/src/components/MonacoEditor.tsx`, `apps/web/src/pages/SessionPage.tsx`): lazy
  Monaco editor with tabs, unsaved tracking, search, error/quote diagnostics and markers, save
  diff, History with rollback, Git status/diff/stage/commit, approval-gated Git operations, and
  terminal panel.
- **Classic Studio** (`web/studio/{state,app,views,styles.css}`): Workspace tools with Files,
  Terminal, Git, and History tabs, guarded Git approval flow, clone/branch import, and rollback.
- **Project import** (FR-PROJ-03): Git clone into a validated target under the workspace root
  with branch selection and traversal guards.

## Verified invariants

- Absolute paths, traversal, binary files, and secret files are rejected for writes.
- Editor saves are size-capped, atomic, hashed, diffed, and audited; rollback restores original
  content and blocks when newer edits would be overwritten.
- Terminal commands reject shell metacharacters and non-allow-listed executables, enforce
  timeout/output caps, and produce audit records.
- Destructive/remote Git operations never run without an approved, matching, single-use
  approval; unapproved/reused approvals return `409` (`approval_not_approved`,
  `approval_already_used`), mismatches return `approval_mismatch`.
- Clone URLs with embedded credentials, non-https/file schemes, and relative `file://` paths are
  rejected; imported branches are selectable.
- React tests cover save/rollback, terminal rejection and clone branch selection, and guarded
  Git reset with approve/reject; classic Studio tests cover the workspace tool views.

## Docs updated

`docs/product/acceptance-criteria.md`, `docs/product/feature-matrix.md`,
`docs/product/roadmap.md`, `docs/product/user-stories.md`, `docs/product/route-parity.md`,
`docs/guides/studio.md`, `docs/api/reference.md`, progress docs, `PROJECT_STATUS.md`,
`REMAINING_WORK.md`, `CURRENT_STATE_AUDIT.md`.

## Limitations

- The terminal is allow-listed and bounded, not a secure sandbox; it runs with the gateway user's
  permissions in the project root.
- Live external provider smoke/comparison with real credentials remains pending and is not claimed.
- PostgreSQL is unverified; SQLite is the only verified runtime.
- Full browser E2E is not part of this gate; Vitest, production build, and axe a11y checks were run.
- Workspace rollback covers saves recorded through the workspace editor; agent-applied diffs are
  governed by P09 approval/checkpoint behavior.
