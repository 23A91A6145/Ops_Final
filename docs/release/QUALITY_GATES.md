# Quality Gates

Date: 2026-12-21 (local; Phase 5 stabilization refresh)  
Scope: existing OPS repo. No CI GitHub Actions run was executed by this session.

## Enforced/configured gates (local/config)

| Gate | Command / config | Result (this session) | Evidence |
|---|---|---|---|
| Python lint | `.venv/bin/ruff check .` | PASS | terminal run |
| Python format | `.venv/bin/ruff format --check .` | PASS (`491 files already formatted`) | terminal run |
| Python type check | `.venv/bin/mypy src/ops` | PASS (`Success: no issues found in 158 source files`) | terminal run |
| Python tests | `.venv/bin/pytest -o addopts="" -q -W error::ResourceWarning` | PASS (`448 passed, 1 skipped`) | terminal run |
| Python coverage | `.venv/bin/pytest -o addopts="" -q --cov=src/ops --cov-report=term-missing:skip-covered --cov-fail-under=80 -W error::ResourceWarning` | PASS (`84.18%`, threshold 80%) | terminal run |
| Web typecheck | `npm run typecheck` (all workspaces) | PASS | terminal run |
| Web lint | `npm run lint` (all workspaces) | PASS | terminal run |
| Web unit tests | `npm --prefix apps/web run test -- --run` | PASS (`59 passed`, 12 files) | terminal run |
| Web coverage thresholds | `npm --prefix apps/web run test -- --run --coverage` | PASS (`66.69% statements / 56.06% branches / 64.76% functions / 66.99% lines`; thresholds 60/50/55/60) | terminal run |
| Web build | `npm run build:web` | PASS | terminal run |
| Studio tests | `node --test web/studio/tests/*.test.js` | PASS (`31 passed`) | terminal run |
| VS Code tests | `npm --prefix extensions/vscode test` | PASS (`6 passed`) | terminal run |
| Docs build | `.venv/bin/python scripts/build_docs_site.py` | PASS (`34 pages`) | terminal run |
| A11y smoke | `npm run test:a11y` | PASS (`82 authenticated page/width combinations; 0 violations; 0 overflow; rerun 2026-12-21`) | `build/a11y/report.json` |
| E2E smoke (CDP) | `npm run test:e2e` | PASS (`12 steps`; includes React workflows/memory/projects; rerun 2026-12-21) | `build/e2e/report.json` |
| E2E smoke (Playwright) | `PLAYWRIGHT_EXECUTABLE_PATH=/usr/bin/google-chrome npm run test:e2e:playwright` | PASS (`1 passed`; includes Projects create/archive/restore and React memory; rerun 2026-12-21) | `build/playwright-results/` |
| Dependency audit | `npm audit --audit-level=high` and `npm audit --omit=dev --audit-level=high` | PASS (`0 vulnerabilities`) | terminal run |
| PostgreSQL migration smoke | `OPS_TEST_POSTGRES_URL=postgresql+psycopg://ops:ops@127.0.0.1:55432/ops .venv/bin/python scripts/check_postgres.py --report build/load/postgres_migration.json` against ephemeral `postgres:16-alpine` | PASS (revision `0003_optimizer_evaluations`; upgrade/downgrade/upgrade; required tables verified) |
| PostgreSQL `0002→0003` idempotency/data preservation | disposable `postgres:16-alpine`; `alembic upgrade 0002`, manually create runtime optimizer tables with one eval/result row, `alembic upgrade head`, verify indexes/rows, rerun `upgrade head`, `downgrade 0002`, verify rows/tables preserved, `upgrade head` again | PASS (index set and row counts preserved) |
| Live full lifecycle | `.venv/bin/python scripts/live_lifecycle_acceptance.py` | PASS (`25/25` checks; rerun 2026-12-21; isolated gateway + local stub provider; includes approval, rollback, memory/workflows, account export, auth reset, restart persistence) | terminal run |
| Redis distributed rate limit | `pytest tests/unit/test_rate_limit_redis.py`, `python scripts/rate_limit_multi_instance_check.py` | PASS in prior local run (`ok:true`, counts `200:4`, `429:8`); not rerun in final pass | `build/load/rate_limit_multi_instance.json` |

## CI workflow status (code-inspected)

Source: `.github/workflows/ci.yml`, `.github/workflows/docs.yml`, `.github/workflows/release.yml`.

- `ci.yml` jobs: `checks` (ruff/format/mypy/pytest with `--cov-fail-under=80`/gitleaks), `studio`, `web` (typecheck, lint, tests with coverage, `npm audit --omit=dev --audit-level=high`, build, a11y), `e2e` (CDP), `playwright` (browser install + artifact upload), `redis` (service + unit + multi-instance proof + artifact), `postgres` (service + migration smoke + artifact), `docs` (static docs build), `vscode` (test + package), `package` (source archive, checksums, install + mock smoke).
- `docs.yml` builds and deploys the static docs site on docs changes; `release.yml` defines Linux/macOS/Windows/VS Code/Studio packaging and publish jobs.
- CI execution on GitHub for this dirty local worktree: **NOT VERIFIED**. Local YAML parsing succeeded; workflows were not run on Actions here.

## Remaining unverified external gates

- GitHub Actions execution, artifacts, and signed release builds.
- Live external provider/embedding smoke with user credentials (mock-backed provider embeddings are tested locally; provider-backed quality is unverified).
- OS/container execution-isolation proof and independent penetration test/IDOR review.
- PostgreSQL application runtime (explicitly unsupported by project decision; migration smoke only).
- Staging deploy/rollback drill and native desktop packaging.

## Status

**VERIFIED LOCALLY (beta)** with the external blockers above; not a production/security certification or GitHub-executed CI result. Latest fresh stabilization evidence: Python 448 passed / 1 skipped at 84.18% coverage, ruff/format 491 files, mypy 158 files, web 59 tests / 12 files at 66.69/56.06/64.76/66.99 coverage, web typecheck/lint/build, Alembic `0003_optimizer_evaluations` migration tests and local DB upgrade, PostgreSQL migration smoke at `0003`, explicit `0002→0003` idempotency/data preservation, a11y 82 combos / 0 violations/overflow, CDP 12 steps, Playwright 1 passed, lifecycle 25/25, and Linux source package + `SHA256SUMS` verified.
