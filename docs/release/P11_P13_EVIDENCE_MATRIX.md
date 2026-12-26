# P11–P13 criterion evidence matrix

- **Date:** 2026-12-19
- **Scope:** Single reconciliation of P11 (memory), P12 (SDLC workflows), and P13 (QA/security/integration) criteria.
- **Labels:** `ACCEPTED (local)` · `PASS (local)` · `NOT CI-EXECUTED` · `BLOCKED` · `NOT VERIFIED`.
- **Authoritative sources:** `P11_GATE.md`, `P12_GATE.md`, `P13_GATE.md`, `docs/release/P11_ACCEPTANCE_REPORT.md`, `docs/release/P12_ACCEPTANCE_REPORT.md`, `tests/`, `.github/workflows/ci.yml`.

## Latest local verification snapshot (Phase B3 re-run, 2026-12-19)

| Check | Command | Result | Status |
|---|---|---|---|
| Python suite + coverage | `.venv/bin/pytest -o addopts="" -q --cov=src/ops --cov-report=term-missing:skip-covered --cov-fail-under=80` | 448 passed, 1 skipped, 84.18% coverage with `-W error::ResourceWarning` (2026-12-21 stabilization; prior 387/84.66% snapshot) | PASS (local) |
| Lint | `.venv/bin/ruff check .` | Pass | PASS (local) |
| Format | `.venv/bin/ruff format --check .` | 491 files formatted (2026-12-21 stabilization) | PASS (local) |
| Types | `.venv/bin/mypy src/ops` | 158 source files, no issues (2026-12-21 stabilization) | PASS (local) |
| Web | `typecheck`, `lint`, `test -- --run --coverage`, `build` | 59 passed / 12 files; 66.69/56.06/64.76/66.99 coverage (2026-12-21 stabilization; prior snapshot 35 passed) | PASS (local) |
| Studio | `node --test web/studio/tests/*.test.js` | 31 passed | PASS (local, prior run) |
| VS Code | `npm --prefix extensions/vscode test` | 6 passed | PASS (local, prior run) |
| A11y | `npm run test:a11y` | 54 route/width combos at gate; latest 2026-12-20 run: 58 authenticated combos, 0 violations, 0 overflow | PASS (local) |
| Playwright smoke | `PLAYWRIGHT_EXECUTABLE_PATH=/usr/bin/google-chrome OPS_E2E_PORT=<port> node node_modules/@playwright/test/cli.js test --reporter=line` | 1 passed | PASS (local) |
| Redis multi-instance | `scripts/rate_limit_multi_instance_check.py` | `ok:true`, `200:4`, `429:8` | PASS (local) |
| Provider smoke harness | `scripts/live_provider_smoke.py` | unconfigured → `SKIPPED_UNCONFIGURED`; mock → `PASS` | BLOCKED for real providers (credentials) |
| Full isolated lifecycle | `.venv/bin/python scripts/live_lifecycle_acceptance.py` | 25/25 checks including `15_account_export`, approval/resume, rollback, memory/workflows, auth reset, restart persistence | PASS (local) |
| GitHub Actions | `.github/workflows/ci.yml` | YAML validated; no Actions execution | NOT CI-EXECUTED |

## P11 — Memory / RAG

| Criterion | Status | Evidence |
|---|---|---|
| Per-user/workspace/project memory isolation and deletion | ACCEPTED (local) | `P11_GATE.md`, `P11_ACCEPTANCE_REPORT.md`, `test_p11_memory.py`, `test_p13_security_regressions.py` |
| Memory add/list/search/delete/clear APIs | PASS (local) | `memory_routes.py`, `memory/project.py`, `test_p11_memory.py` |
| Session memory list/delete, redaction, retention | PASS (local) | `memory/files.py`, P11 gate |
| Trust labels, policy-kind rejection, poisoning defenses | PASS (local) | P11/P13 tests; untrusted text is evidence, not policy |
| Ignore-aware scoped FTS5 index and migration | PASS (local) | `index/store.py`, `index/retrieve.py`, P11 tests |
| Opt-in deterministic local embeddings | PASS (local) | P11 tests; local hash only |
| React `/memory` + classic Studio Memory | PASS (local) | `MemoryPage.tsx`, `web/studio/*`, web/Studio tests, Playwright smoke |
| Provider-backed embedding quality/adapters | NOT VERIFIED | Not implemented; requires separate provider work/credentials |

## P12 — SDLC workflows

| Criterion | Status | Evidence |
|---|---|---|
| Persistent workflow board CRUD, tasks, citations, gates | ACCEPTED (local) | `P12_GATE.md`, `P12_ACCEPTANCE_REPORT.md`, `test_p12_workflows.py`, restart persistence test |
| Research fact citations require source URL/excerpt; assumptions labelled | PASS (local) | `workflows/store.py`, P12 tests |
| Approval gates approve/reject; conflict handling | PASS (local) | store/routes/UI, P13 conflict regression 409 |
| Role/CSRF/workspace isolation | PASS (local) | route guards, `test_p13_security_regressions.py` |
| Release-readiness is planning/config-check only | PASS (local) | `workflows/release.py` (`deployment_executed:false`, `mode:planning_config_check_only`) |
| React `/workflows`, classic Studio, contracts/SDK | PASS (local) | `WorkflowsPage.tsx`, `web/studio/*`, `packages/contracts`, `packages/sdk`, web/Studio tests |
| Deployment/publish/tag/push | NOT VERIFIED / not performed | Explicitly out of scope; no release action |

## P13 — QA / security / integration

| Criterion | Status | Evidence |
|---|---|---|
| Auth/CSRF/RBAC/isolation regression suite | PASS (local) | `test_p13_security_regressions.py`, `test_p0_security_fixes.py` |
| Coverage threshold 80% enforced locally | PASS (local) | 84.66% at gate; 84.18% latest 2026-12-21 stabilization; configured in CI |
| OWASP LLM mapping assessment/tests | PASS (local) | `docs/security/owasp-llm-top10.md`, targeted regression tests; not certification |
| CDP + Playwright browser smoke | PASS (local) | `scripts/e2e_smoke.mjs`, `tests/e2e_playwright/smoke.spec.ts`; system Chrome on local host |
| Real Redis multi-instance enforcement | PASS (local) | `tests/unit/test_rate_limit_redis.py`, `scripts/rate_limit_multi_instance_check.py` |
| CI workflow configured (coverage, Playwright, Redis) | NOT CI-EXECUTED | `.github/workflows/ci.yml` YAML validated; no GitHub Actions run |
| Managed Chromium in Playwright | NOT VERIFIED locally | Managed Chromium unsupported on local `ubuntu26.04-x64`; system Chrome used; CI install not executed |
| Live external provider smoke/comparison | BLOCKED | Requires user-provided provider credentials/env var names |
| Verified OS/container sandbox | BLOCKED / NOT VERIFIED | Allow-listed execution only; no sandbox proof |
| Independent penetration test / IDOR audit | NOT VERIFIED | No external security audit performed |
| Staging deploy/rollback drill | BLOCKED | Requires target deployment and authorization |
| Native desktop/VS Code packaging | BLOCKED / NOT VERIFIED | Host GTK/WebKit and platform signing unavailable |
| Release approval/artifacts/tags | BLOCKED | Explicit approval required; none created |
