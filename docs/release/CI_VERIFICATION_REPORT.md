# CI Verification Report

Date: 2026-12-19  
Status: **PARTIAL / NOT EXECUTED ON GITHUB**

## Inspected workflow

- `.github/workflows/ci.yml` (existing workflow, updated locally this session)

## Current CI jobs (code-inspected)

- `checks`: Python install, `ruff check .`, `ruff format --check .`, `mypy src/ops`, `pytest` with coverage (`--cov=src/ops --cov-report=term-missing:skip-covered --cov-fail-under=80`), gitleaks.
- `studio`: Node 22, syntax check of `web/studio/*.js` and tests, `node --test`.
- `web`: Node 22, `npm ci`, typecheck, lint, `npm --prefix apps/web run test -- --run --coverage`, build, a11y, upload artifact.
- `e2e`: Python+Node install, web build, `npm run test:e2e` (CDP smoke script).
- `vscode`: npm ci/test/package.
- `package`: source archive build, checksum verify, install/smoke.

## Local evidence (this session)

- `ruff check .` PASS
- `ruff format --check .` PASS
- `mypy src/ops` PASS
- `pytest -o addopts="" -q` PASS (380 passed)
- `pytest --cov=src/ops --cov-fail-under=80` PASS (85% total, manual run)
- `npm --prefix apps/web run typecheck` PASS
- `npm --prefix apps/web run test -- --run --coverage` PASS (thresholds configured)
- `npm --prefix apps/web run build` PASS
- `npm run test:e2e` PASS (CDP smoke)
- `npm run test:a11y` PASS (P13)

## Gaps

- GitHub Actions workflow was **not executed** from this dirty local worktree.
- No Playwright browser E2E job; current e2e is CDP smoke (`scripts/e2e_smoke.mjs`).
- No PostgreSQL service/integration job.
- No multi-instance/distributed rate-limit job (Redis service not wired in CI).
- No DAST/pen-test/sandbox verification job.
- Dependency security: gitleaks + `npm audit` local evidence; Python dependency audit not added as blocking CI step.

## Required for CI signoff

1. Push/PR run on GitHub Actions with all jobs green.
2. Add Playwright tests and CI job with traces/screenshots artifacts.
3. Add Postgres service job for migration/runtime smoke.
4. Add Redis-backed rate-limit integration job (or explicitly scope single-process mode).
