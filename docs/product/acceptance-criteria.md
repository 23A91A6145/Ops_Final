# Acceptance criteria and release gates (P01)

## 1. Global definition of done (every stage)

- [ ] Implementation exists and is wired to real data (no fake functionality).
- [ ] Required tests added and **executed**; results reported with commands.
- [ ] Formatting, linting, and type checks pass for touched code.
- [ ] Errors handled; secrets not logged; new trust boundaries reviewed.
- [ ] Docs updated (product/architecture/guide + `docs/progress/`).
- [ ] Remaining limitations stated explicitly.

## 2. Per-stage acceptance

### P01 — Product spec
- [ ] All files in `docs/product/` exist and cross-link.
- [ ] Feature matrix cites code evidence for every status.
- [ ] 20 journeys covered; unresolved items marked **UNKNOWN**.
- [ ] No proprietary content reproduced.

### P02 — Architecture
- [ ] ADR-0001..0008 present; each has context/decision/consequences.
- [ ] Diagrams parse (Mermaid) and match the code inventory.
- [ ] Trust boundaries explicitly separate app code, model output, provider responses, tools.
- [ ] API/DB/migration/desktop strategies documented; gaps named.

### P03 — Scaffold
- [ ] `apps/web` starts via documented command; `/next` loads.
- [ ] `packages/contracts` shared types compile; CI runs lint/type/test.
- [ ] `scripts/{setup,dev,test,lint,build}.sh` fail clearly without prerequisites.

### P04 — UI
- [ ] Route parity checklist signed off; Obsidian default persists.
- [ ] No horizontal overflow at 360/768/1280/1440 widths.
- [ ] Keyboard paths and labelled controls verified; reduced motion works.
- [ ] Monaco opens/edits/saves a real file.

### P05 — Auth/roles
- [ ] Verification/recovery tokens single-use and expiring; roles enforced server-side.
- [ ] Cross-user/workspace access attempts rejected in tests.
- [ ] Account deletion removes sessions and scoped data.
- [x] Account data export is session-gated, workspace-scoped, and excludes password hashes/tokens/API keys/other workspaces (`tests/unit/test_account_export.py`, lifecycle `15_account_export`).

### P06 — DB/API
- [ ] Alembic upgrade/downgrade round-trips on a clean DB.
- [ ] Target entities and ownership columns exist; indexes justify query paths.
- [ ] `/api/v1` façade returns typed schemas; no ORM objects leak.
- [ ] Pagination/filter/sort contracts tested.

### P07 — Providers
- [ ] Every adapter passes contract tests for declared capabilities.
- [ ] Unsupported capability → clear error; no silent fallback.
- [ ] Credentials never returned/logged; SSRF-safe URL handling.

### P08 — Router
- [ ] Explain record for every decision.
- [ ] Paid/private invariants hold under randomized tests.
- [ ] Retry-after and circuit breaker bounded; Router Lab shows evidence.

### P09 — Agent
- [x] Resume/cancel/timeout tests pass; checkpoints restore context.
- [x] High-risk changes require approval; trace is complete.
- [x] Untrusted content cannot alter permissions.

### P10 — Workspace
- [x] Path traversal, absolute path, binary/secret writes rejected.
- [x] Command allow-list/timeout/output cap tested; destructive Git gated.
- [x] Rollback restores original content with audit.

### P11 — Memory
- [x] Per-user/project isolation; deletion removes memory.
- [x] Ignore rules respected; no blind embedding.
- [x] Poisoning tests demonstrate untrusted text cannot become policy.

### P12 — SDLC
- [x] End-to-end workflow board with tasks, fact/assumption citations, approval gates, and planning-only release-readiness check. (ACCEPTED locally 2026-12-19, `P12_GATE.md`/`docs/release/P12_ACCEPTANCE_REPORT.md`; no deploy/publish/tag/push.)
- [x] Research cites sources; facts vs assumptions labelled. (fact citation URL/excerpt validation; assumption kind labelled; `test_p12_workflows.py`)
- [x] Deployment remains planning/config-check only. (`deployment_executed:false`, `mode:planning_config_check_only`)

### P13 — QA/security
- [ ] E2E in CI covers register→login→provider→session→edit→test→approve→logout. (CDP + Playwright smoke configured in CI and pass locally; **GitHub Actions NOT EXECUTED**, so CI status is unverified.)
- [x] Coverage threshold enforced locally (80%; latest 84.99%) and OWASP LLM mapping has tests/assessment (`P13_GATE.md`, `docs/security/owasp-llm-top10.md`); GitHub Actions execution not verified.
- [x] a11y report published (58 authenticated route/width combinations, 0 violations/overflow as of 2026-12-20), performance evidence and known limitations updated (`P13_GATE.md`, `build/a11y/report.json`, `docs/release/PERFORMANCE_TEST_REPORT.md`).

### P14 — Release
- [ ] Production build + Postgres migration verified.
- [ ] Clean install, backup/restore, and smoke test pass.
- [ ] Installers built only for tested platforms; checksums + notes published.
- [ ] Known limitations published with the candidate.

## 3. Evidence commands (current tree)

```bash
pytest -o addopts="" -q
ruff check . && ruff format --check .
mypy src/ops
node --test web/studio/tests/*.test.js
(cd extensions/vscode && npm test)
python scripts/build_docs_site.py
python scripts/preflight.py
bash scripts/package_linux.sh
```

## 4. Honesty rules

- Never report a test as passing unless it was executed in this environment.
- "Skipped" is not "passed"; "config check" is not a live provider call.
- Estimates, forecasts, and benchmark numbers must be labelled and sourced.
- Do not claim sandbox security, production SaaS readiness, or parity with other tools without
  evidence.
