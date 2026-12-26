# Requirement Traceability Matrix

Date: 2026-12-19  
Status: evidence-based; no unexecuted claim marked PASS. CI jobs are configured locally but GitHub Actions was not executed.

| Requirement | Implementation | Test/Evidence | Status |
|---|---|---|---|
| P11 memory isolation/delete | `src/ops/memory/project.py`, `src/ops/gateway/memory_routes.py` | P11 gate, P13 regressions, CDP + Playwright memory CRUD | PASS (local), ACCEPTED |
| P11 ignore rules/no secret index | `src/ops/index/store.py`, `src/ops/index/retrieve.py` | P11 gate/code inspection | PASS (local) |
| P11 poisoning/untrusted memory not policy | context/memory handling | P11 gate poisoning tests | PASS (local) |
| P12 workflow CRUD/persistence | `src/ops/workflows/store.py`, `workflow_routes.py` | `test_p12_workflows.py`, P13 restart test, CDP + Playwright | PASS (local), ACCEPTED |
| P12 citations facts require source URL | `WorkflowStore.add_citation` | `test_p12_workflows.py`, CDP negative | PASS |
| P12 approval gates/conflict | workflow store/routes | P13 regression conflict 409, CDP/Playwright | PASS |
| P12 release readiness planning-only | `src/ops/workflows/release.py` | P13/e2e `deployment_executed:false` | PASS |
| P13 auth/CSRF/workspace isolation regressions | gateway routes/auth | `test_p13_security_regressions.py` | PASS (local) |
| P13 browser E2E smoke (CDP) | `scripts/e2e_smoke.mjs` | `build/e2e/report.json` PASS | PASS (smoke) |
| P13 coverage measured and enforced locally | pytest-cov/web vitest coverage | backend `84.70%`, web `63.59%` statements; CI jobs configured | PASS (local), CI NOT EXECUTED |
| Protected React routes after logout | `apps/web/src/App.tsx` RequireAuth | web tests + Playwright redirect | PASS |
| Inbound rate limiting | `src/ops/gateway/rate_limit.py`, app middleware | 9 rate-limit tests, load report, P0 regressions | PASS (local) |
| Distributed/shared rate limiting | Redis backend abstraction | `test_rate_limit_redis.py` with real Redis | PASS (local) |
| Real Redis multi-instance enforcement | `rate_limit.backend=redis` | `scripts/rate_limit_multi_instance_check.py`: `200:4`, `429:8` | PASS (local) |
| Real multi-instance CPU/RSS sample | `/proc` sampling in multi-instance script | `build/load/rate_limit_multi_instance.json` | PASS (bounded local) |
| P0 chat auth policy | `AuthConfig.require_session_for_chat`, `routes.py` | `test_p0_security_fixes.py` | PASS |
| P0 chunked body limit | `app.py` middleware | chunked 413 regression | PASS |
| PostgreSQL migration runtime | Alembic + ephemeral postgres | upgrade/downgrade/upgrade smoke | PARTIAL (migration only) |
| PostgreSQL app-store runtime | many stores use `sqlite3` directly | code inspection + decision doc | NOT SUPPORTED |
| Live provider integration | provider adapters/registry | `scripts/live_provider_smoke.py`: skip/mock PASS | BLOCKED (credentials) |
| Playwright CI E2E | `playwright.config.ts`, smoke spec, CI job | local `1 passed` with system Chrome | PASS (local), CI NOT EXECUTED |
| Sandbox isolation | runner allow-list/path checks | code inspection/tests | NOT VERIFIED (not OS sandbox) |
| Independent security assessment | n/a | none | NOT VERIFIED |
| CI executed on GitHub | `.github/workflows/ci.yml` | local commands only | NOT VERIFIED |
| Release/deploy readiness | docs/checklists | no staging deploy/rollback drill | NOT READY |
