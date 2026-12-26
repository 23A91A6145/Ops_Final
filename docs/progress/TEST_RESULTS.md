# Test results (latest)

> **Historical counts (superseded).** Latest verified local run (2026-12-21, Phase 5 stabilization): Python 448 passed / 1 skipped, 84.18% coverage with `-W error::ResourceWarning`; ruff check/format (491 files) and mypy (158 files) pass; web 59 passed in 12 files (66.69/56.06/64.76/66.99 coverage); Alembic head `0003_optimizer_evaluations` with migration tests; Studio 31 passed; VS Code 6 passed; docs 34 pages; CDP smoke 12 steps; Playwright system-Chrome smoke 1 passed including `/models`, `/planner`, `/insights`, `/extensions`, `/projects`; a11y 82 authenticated combos / 0 violations / 0 overflow (prior local); PostgreSQL migration smoke passed at `0002` (not rerun for `0003`); live isolated auth/account journey 15/15; full isolated lifecycle 25/25 (`scripts/live_lifecycle_acceptance.py`, including `15_account_export`); Linux source package + `SHA256SUMS` verified after rebuild; startup regression tests in `tests/unit/test_startup_lifecycle.py`, `test_part09_service.py`, and `test_config.py`; account export test in `tests/unit/test_account_export.py`. See `PROJECT_STATUS.md`, `docs/architecture/current-state.md`, and `P13_GATE.md`.

| Suite | Command | Result |
|---|---|---|
| Python | `.venv/bin/pytest -o addopts="" -q` | **363 passed** |
| P06 migration/API | `.venv/bin/pytest -o addopts="" -q tests/unit/test_p06_data_api.py` | **16 passed** |
| P07 provider contract | `.venv/bin/pytest -o addopts="" -q tests/unit/test_p07_providers.py` | **9 passed** |
| P08 router/resilience/Lab | `.venv/bin/pytest -o addopts="" -q tests/unit/test_p08_router.py` | **9 passed** |
| P09 agent approval/recoverability | `.venv/bin/pytest -o addopts="" -q tests/unit/test_p09_agent_hardening.py` | **12 passed** |
| P10 workspace tools | `.venv/bin/pytest -o addopts="" -q tests/unit/test_p10_workspace_tools.py` | **8 passed** |
| P11 memory/RAG | `.venv/bin/pytest -o addopts="" -q tests/unit/test_p11_memory.py` | **8 passed** |
| Lint/format/types | `ruff check .`, `ruff format --check .`, `mypy src/ops` | pass (409 files formatted, 132 mypy source files) |
| React | `npm run typecheck && npm run lint && npm test && npm run build:web` | 33 tests passed; build passed |
| Legacy Studio | `node --test web/studio/tests/*.test.js` | 30 passed |
| VS Code extension | `(cd extensions/vscode && npm test)` | 6 passed |
| a11y | `npm run test:a11y` | 50 combos; 0 violations/overflow |
| Docs site | `.venv/bin/python scripts/build_docs_site.py` | 34 pages |
| Dependency audit | `npm audit --omit=dev --audit-level=high` | 0 vulnerabilities |

Re-verified 2026-12-19 during the P11 memory gate (docs site rebuilt: 34 pages; web typecheck/lint/test/build and a11y 50 combos pass; dependency audit 0 vulnerabilities). P07 numbers remain recorded in `P07_GATE.md`; P09–P11 numbers are in `P09_GATE.md`, `P10_GATE.md`, and `P11_GATE.md`.

Report: `build/a11y/report.json`. Detailed gate evidence: `P04_P05_GATE.md`, `P06_GATE.md`, `P07_GATE.md`, `P08_GATE.md`, `P09_GATE.md`, `P10_GATE.md`, `P11_GATE.md`.
