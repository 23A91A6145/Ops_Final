# P11 review gate

> **Post-gate note (2026-12-20):** ACCEPTED locally after this gate; see `docs/release/P11_ACCEPTANCE_REPORT.md`. Latest full local run: 399 passed / 1 skipped, 84.82% coverage with `-W error::ResourceWarning` (the 363 count below is the original gate snapshot).

- **Date:** 2026-12-19
- **Scope:** Memory/RAG (existing roadmap P11; latest prompt P13 memory/index)
- **Result:** **Gate passed locally** (2026-12-19). Awaiting explicit review/acceptance before P12.
- **Release state:** No commit, tag, push, deploy, or published artifact was created.

## Gate evidence

| Check | Command | Result |
|---|---|---|
| Python tests | `.venv/bin/pytest -o addopts="" -q` | **363 passed** |
| P11 tests | `.venv/bin/pytest -o addopts="" -q tests/unit/test_p11_memory.py` | **8 passed** |
| Python lint | `.venv/bin/ruff check .` | pass |
| Python format | `.venv/bin/ruff format --check .` | pass (409 files formatted) |
| Python types | `.venv/bin/mypy src/ops` | pass (132 source files) |
| Web types | `npm run typecheck` | pass |
| Web lint | `npm run lint` | pass |
| Web tests | `npm run test -- --run` | **33 passed** (8 files) |
| Web build | `npm run build` | pass |
| Browser/a11y smoke | `npm run test:a11y` | **50 page/width combos**, 0 axe violations, 0 horizontal overflow |
| Legacy Studio | `node --test web/studio/tests/*.test.js` | **30 passed** |
| VS Code extension | `npm --prefix extensions/vscode test` | **6 passed** |
| Docs site | `.venv/bin/python scripts/build_docs_site.py` | 34 pages built |
| Dependency audit | `npm audit --omit=dev --audit-level=high` | **0 vulnerabilities** |

Axe/overflow report: `build/a11y/report.json`.

## Implemented

- **Project memory store** (`src/ops/memory/project.py`): SQLite `project_memories` table scoped by
  `(workspace_id, user_id, project_root)`, kinds `fact`/`preference`/`decision`/`note`/`procedure`
  (policy kind rejected), `trusted` only for `source=user`, secret redaction on storage, tags,
  newest-`max_items` retention, and scoped add/list/search/get/delete/clear/stats.
- **Session memory store** (`src/ops/memory/files.py`): `list_sessions` (workspace-scoped,
  redacted files) and `delete_session` with symlink/containment checks.
- **Gateway wiring and APIs** (`src/ops/gateway/state.py`, `routes.py`, `memory_routes.py`):
  context route indexes with `discover_index_paths` under the scoped index; `GatewayState` creates
  the project-memory store; `/v1/ops/memory/*` exposes entries, delete, clear, sessions,
  session delete, index status/build, and index search. Mutations require session/CSRF and write
  audit records; responses state that memory is evidence, never policy.
- **Scoped indexing** (`src/ops/index/retrieve.py`): `index_scope` isolates files/chunks by
  workspace/project; legacy schema migration adds scopes; discovery honours `.gitignore`/ignore
  rules, hidden paths, secret paths, symlinks, and exclude globs; search/all_chunks/top_symbols/
  stats/delete_scope are scope-aware; opt-in deterministic local hash embeddings are stored and
  blended into search only when `index.use_embeddings` is enabled.
- **Context builder** (`src/ops/context/builder.py`): optional project memory, trusted/untrusted
  titles, priority ordering, memory treated as untrusted evidence in delimited blocks, and scoped
  retrieval. Untrusted text cannot alter system/task/plan/policy blocks.
- **Task/CLI integration** (`src/ops/tasks/api.py`, `src/ops/cli/main.py`): scoped index build and
  context construction with project root/workspace/user scope.
- **Contracts and SDK** (`packages/contracts/src/index.ts`, `packages/sdk/src/index.ts`): memory
  types, API paths, `memory` route, and client methods for entries, clear, sessions, index build,
  and index search.
- **React Memory page** (`apps/web/src/pages/MemoryPage.tsx`, `App.tsx`, `lib/api.ts`,
  `lib/navigation.ts`): project-root scope form, stats, add-memory form, clear confirmation,
  entry list with trust labels and delete, index build/search, and session-memory inspection
  and deletion.
- **Classic Studio parity** (`web/studio/{state,app,views,styles.css}`): Memory route and view
  with scope loading, entries/clear/add, index build/search, and session-memory deletion.

## Verified invariants

- Memory entries are isolated by workspace, user, and absolute project root; other users or
  projects cannot list or delete them (404 on cross-user delete).
- Deletion removes entries from the scope; clear also removes scoped index rows when requested.
- Session memory listing/deletion is workspace-scoped, redacts secret-like values, and rejects
  missing sessions with 404.
- Untrusted sources are labelled untrusted and never trusted; policy-kind and empty entries are
  rejected; secret-like strings are redacted before storage; retention keeps the newest entries.
- Ignore rules, hidden paths, secret paths, and exclude globs prevent files from entering the
  index; scoped searches only return matching-scope chunks.
- Poisoning tests show untrusted memory remains delimited evidence, cannot mutate policy/system
  content, and is ordered below trusted rules.
- Legacy unscoped index schema migrates and remains searchable after scoped indexing.
- React and classic Studio tests cover memory rendering, trust labels, add/delete/search/clear
  controls, and session-memory controls.

## Docs updated

`docs/product/acceptance-criteria.md`, `docs/product/feature-matrix.md`,
`docs/product/roadmap.md`, `docs/product/user-stories.md`, `docs/product/route-parity.md`,
`docs/guides/studio.md`, `docs/api/reference.md`, progress docs, `PROJECT_STATUS.md`,
`REMAINING_WORK.md`, `CURRENT_STATE_AUDIT.md`, `FEATURE_COMPLETION_MATRIX.md`.

## Limitations

- Provider-backed embeddings/adapters are not implemented; verified embeddings are opt-in,
  deterministic local hash vectors, and semantic quality is not claimed.
- Live external provider smoke/comparison with real credentials remains pending and is not claimed.
- PostgreSQL remains unverified; SQLite is the only verified runtime.
- The a11y runner audited 12 routes at 4 widths plus palette/mobile drawer locally; full browser
  E2E and CI coverage gates are not part of this gate.
- Memory clear/index build act on the caller's scoped project root/index scope; global admin
  storage wipe is intentionally not exposed through the Studio memory API.
