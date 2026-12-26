# P13 Gate — QA / security / integration (local)

> **Post-gate note (2026-12-20, latest increment):** Original counts below are the 2026-12-19 gate snapshot. Latest local run after account export, React server settings, Mission task board, workspace-root fix, Studio persistence, `/api/v1` mutation work, React route completion, startup repair, cleanup, and lifecycle verification: 416 passed / 1 skipped, 84.99% coverage with `-W error::ResourceWarning`; ruff/format 468 files; mypy 146 source files; web 45 tests in 11 files (68.49/57.78/67.15/68.45 coverage); a11y 58 authenticated combinations, 0 violations/overflow; CDP smoke 12 steps; Playwright system-Chrome smoke 1 passed including `/projects`; live auth journey 15/15; full isolated lifecycle 25/25 (`scripts/live_lifecycle_acceptance.py`, including `15_account_export`); PostgreSQL migration smoke `ok` on ephemeral `postgres:16-alpine`; Linux source package + `SHA256SUMS` verified after rebuild. GitHub Actions remains NOT EXECUTED and all external blockers below remain unchanged.

**Date:** 2026-12-19  
**Decision:** VERIFIED LOCALLY with explicit remaining external blockers.

## Scope

Latest prompt P13: evidence-based QA/security/integration pass focused on auth/CSRF/RBAC, workspace isolation, workflow/memory API contracts, agent/tool boundaries, browser E2E, coverage/CI gates, rate limiting, and regression verification. No deployment/release actions.

## Implemented / verified in this pass

- `tests/unit/test_p13_security_regressions.py`: workflow/memory auth, CSRF, workspace isolation, conflict, planning-only readiness, and restart persistence.
- `tests/unit/test_p0_security_fixes.py`: local session required for `/v1/chat/completions` when auth and users exist; explicit opt-out; pre-first-user open behavior; chunked oversized body returns `413 body_too_large`.
- `tests/unit/test_rate_limit_redis.py`: real Redis shared-backend limit enforcement across two limiter instances.
- `scripts/rate_limit_multi_instance_check.py`: two `ops.cli.main serve` processes on ports `18787`/`18788` share Redis; counts `200:4`, `429:8`; records latency/cpu/rss sample.
- `scripts/e2e_smoke.mjs`: CDP/Chrome local mock gateway browser smoke; report `build/e2e/report.json`.
- `tests/e2e_playwright/smoke.spec.ts`: Playwright browser smoke across signup, onboarding, CSRF/invalid negatives, classic workflow CRUD/gate/readiness, classic memory, React workflows/memory, logout, and login.
- `scripts/live_provider_smoke.py`: credential-gated provider smoke harness; skips without credentials and records only redacted status/latency/usage metadata.
- `docs/security/owasp-llm-top10.md`: evidence-based assessment, not certification.
- SQLite backup/restore/integrity CLI flow previously exercised on a temp copy.
- `.github/workflows/ci.yml`: backend coverage `80%`, web coverage, CDP smoke, Playwright, Redis backend unit test, and Redis multi-instance proof.

## Verification

Passed locally:

- `.venv/bin/pytest -o addopts="" -q --cov=src/ops --cov-report=term-missing:skip-covered --cov-fail-under=80` → `385 passed, 1 skipped`, `84.70%` total coverage, threshold reached.
- `.venv/bin/ruff check .` → pass
- `.venv/bin/ruff format --check .` → `443 files already formatted`
- `.venv/bin/mypy src/ops` → `137 source files`, no issues
- `npm --prefix apps/web run test -- --run --coverage` → `35 passed`; statements `63.59%`, branches `54.69%`, functions `59.96%`, lines `63.6%`
- `npm run typecheck`, `npm run lint`, `npm run build:web` → pass
- `node --test web/studio/tests/*.test.js` → `31 passed`
- `npm --prefix extensions/vscode test` → `6 passed` (prior evidence)
- `.venv/bin/python scripts/build_docs_site.py` → `34 pages` (prior evidence)
- `npm audit --omit=dev --audit-level=high` → `0 vulnerabilities` (point-in-time prior evidence)
- `npm run test:a11y` with gateway on `127.0.0.1:8787` → `54` page/width combinations, `0` violations, `0` overflow
- `node scripts/e2e_smoke.mjs` → PASS (CDP smoke)
- `PLAYWRIGHT_EXECUTABLE_PATH=/usr/bin/google-chrome OPS_E2E_PORT=4337 node node_modules/@playwright/test/cli.js test --reporter=line` → `1 passed`
- `OPS_TEST_REDIS_URL=redis://127.0.0.1:16379/0 .venv/bin/pytest -o addopts="" -q tests/unit/test_rate_limit_redis.py` → `1 passed`
- `OPS_TEST_REDIS_URL=redis://127.0.0.1:16379/0 .venv/bin/python scripts/rate_limit_multi_instance_check.py` → `{"ok": true, "ports": [18787, 18788], "counts": {"200": 4, "429": 8}}`
- `.venv/bin/python scripts/live_provider_smoke.py` → `SKIPPED_UNCONFIGURED`; `--provider mock --model mock/mid` → `PASS`

## Limits / not claimed

- Playwright managed Chromium is unsupported on local `ubuntu26.04-x64`; local PASS used system Chrome. CI uses `npx playwright install --with-deps chromium` and has not run here.
- GitHub Actions has not been executed for this dirty worktree.
- Not a penetration test, security certification, or sandbox proof. Terminal execution is allow-listed/bounded, not OS-isolated sandboxing.
- Live external provider smoke remains BLOCKED until credentials/env var names are provided; no secrets were logged.
- PostgreSQL app-runtime remains unsupported; Alembic migration smoke on ephemeral PostgreSQL is not runtime verification.
- Redis proof is local single-host two-process; no production Redis HA, TLS, LB, multi-host, or long soak.
- No commit, tag, push, deploy, publish, or paid-service action performed.

## Verdict

**VERIFIED LOCALLY (P13 QA/integration closure)** — targeted security/contract regressions, coverage thresholds, CDP and Playwright browser smoke, real Redis multi-instance enforcement, bounded CPU/RSS evidence, and CI configuration are in place. Remaining external items are live provider credentials, GitHub Actions execution, sandbox proof, independent pentest, staging deploy/rollback, and release approval.
