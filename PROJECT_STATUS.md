# Project status (Ops / Adaptive Model Optimizer)

**Last updated:** 2026-12-21 (Phase 5 optimizer stabilization: Alembic `0003_optimizer_evaluations`, routing/fallback caps, RouterPage loading/error states, fresh local verification; earlier account data export added end-to-end — `GET /v1/ops/account/export`, contracts/SDK, React Settings download — with workspace-scoped data and secret redaction; React Settings now manages server mode/cap/private patterns/telemetry; Mission Control lists persisted tasks and loads one into the run form; non-default workspace project-root isolation fixed; provider-backed embeddings and `/projects` React page added; Studio controls/actions persisted to SQLite; `/api/v1` run creation and approval decisions added with `Idempotency-Key` replay/conflict handling; React routes `/models`, `/planner`, `/insights`, `/extensions`, `/projects` implemented; PostgreSQL migration smoke script/CI job added; a11y runner audits authenticated routes; final verification: 448 Python tests / 1 skipped, 84.18% coverage, 59 web tests, full isolated lifecycle 25/25, live isolated auth/account journey 15/15, repaired startup defects (root `npm run dev`, actionable missing-config error, `ops restart`, unmanaged-gateway detection), removed unused `ComingSoonPage.tsx`, verified the Linux source package + `SHA256SUMS`; P11/P12 accepted locally; P13 verified locally with external blockers; P10 gate passed locally pending review; P06–P09 accepted locally)  
**Git:** working tree may contain uncommitted changes; **no release tag** is required unless you explicitly create one.  
**License:** MIT (see `LICENSE`, `CITATION.cff`).

## One-paragraph summary

Ops is a local, OpenAI-compatible control layer for coding agents: gateway + quota/routing/planning + Studio web UI + CLI + optional desktop/VS Code/PWA surfaces. The codebase is **beta-quality**: core paths are implemented, tested locally, and documented, but **external validation is incomplete** (no public demo video, no published DOI/arXiv from this repo state, no live multi-user trials recorded here). Treat synthetic evaluation numbers as **not** proof of real-world wins.

## What is true today (verified on this repo state)

- Full Python suite passes: **448 passed, 1 skipped** with **84.18%** total coverage (threshold 80%) under `-W error::ResourceWarning`; ruff check/format (491 files) and mypy (158 source files) pass. Latest 2026-12-21 stabilization verification confirmed Alembic head `0003_optimizer_evaluations` with migration tests, 21 optimizer tests, React typecheck/lint/test/build with **59 web tests / 12 files** (66.69/56.06/64.76/66.99 coverage); prior local browser/a11y/lifecycle evidence retained (Studio 31 tests, VS Code 6 tests, docs 34 pages, 82 authenticated a11y combinations, CDP smoke 12 steps, Playwright system-Chrome smoke 1 passed, PostgreSQL migration smoke on ephemeral `postgres:16-alpine` at revision `0002`, not rerun for `0003`). The latest increment adds workspace-scoped account data export (`GET /v1/ops/account/export`, contracts/SDK, React Settings download, `tests/unit/test_account_export.py`, lifecycle check `15_account_export`), server settings controls in React `/settings`, a persisted task board in `/mission`, and fixes non-default workspace project-root rejection. Final acceptance pass additionally verified a live isolated auth/account journey 15/15 (signup owner → session → email verify single-use → forgot-password `recover` out-of-band → CLI `auth reset` change → new sign-in → restart persistence), the full isolated application lifecycle **25/25** (`scripts/live_lifecycle_acceptance.py`: signup → onboarding → project/files → keys/models/probe upsert → plan → task → agent approval/resume → rollback → verify → memory → workflows → quota → reports → account export → auth reset → restart persistence), and a Linux source package build with verified `SHA256SUMS`; the Studio sign-in screen now surfaces a `Forgot password?` disclosure with the `ops auth reset --email` command. `FINAL_ACCEPTANCE_REPORT.md` is the authoritative verification snapshot.
- **UI/UX completion pass (2026-12-20):** React Home, Onboarding, Settings, Extensions, Insights, Session empty state, Workflows/Memory/Planner/Mission controls, header/mobile shell, toasts, favicons, and light/dark theming were polished; boot-time 401 and favicon 404 removed; custom shared Checkbox/select styling and shared `formatDateTime` added; all page-level "classic Studio" fallback copy removed. Re-verified: zero console/network errors, zero overflow, a11y **82** combos / 0 violations, CDP **12** steps, Playwright **1** passed; latest web coverage is **66.69/56.06/64.76/66.99** (59 tests / 12 files). Other gates: Python 448/1 skipped, 84.18%; Studio 31; VS Code 6; docs 34 pages; live auth 15/15; lifecycle 25/25; npm audit 0.
- **Final launch pass (2026-12-20):** removed the last classic-Studio links/command action from React navigation/Onboarding/account menu, fixed the Vite config loader warning, corrected Projects workflows copy, and added `npm run open` (`scripts/open.sh`) to build, start the managed mock gateway, verify `/next/`, and open onboarding.
- **Sidebar/mobile polish (2026-12-20):** removed desktop sidebar bottom clutter and mobile drawer theme footer, compacted footer, hid zero alert badges, raised drawer over toasts, made stat cards wrap in a responsive two-column mobile grid, fixed Home Session tile wrapping, and expanded README into a detailed page-by-page usage/conclusion guide. Re-verified web 59/59, typecheck/lint/build, a11y 82/0, CDP smoke, and Playwright 1 passed.
- `ruff check .`, `ruff format --check .`, and `mypy src/ops` pass on the working tree.
- Legacy Studio Node tests pass (31) and the VS Code extension tests pass (6); `vsce package` builds `0.1.0`. These are separate from the React gate below.
- React app (`apps/web`): typecheck, lint, build, and **59 web tests** pass locally (`--coverage`: 66.69% statements, 56.06% branches, 64.76% functions, 66.99% lines); `npm run build:web` produces a bundle served at `/next` by the gateway when built. `npm run test:a11y` audits **82 authenticated** route/width combinations (14 routes including `/projects` × 4 widths, plus palette/mobile drawer) with axe-core and document-overflow checks (report `build/a11y/report.json`); its temp gateway signs up an owner and completes onboarding before auditing. All documented routes are present in `/next`: P04 shell, P05 Onboarding, P08 `/quota` + `/router`, models/providers `/models`, P09 `/mission` + `/planner`, P10 `/session` workspace tools, P11 `/memory` with provider embedding controls, P12 `/workflows` + `/insights`, `/projects` (create/import/overview/settings/archive/restore/delete), `/settings` (server mode/cap/private patterns/telemetry plus account export download), and `/extensions`. `/mission` also lists persisted tasks and can load one into the run form. The unused `ComingSoonPage.tsx` placeholder was removed during the 2026-12-20 cleanup pass. Playwright smoke (`tests/e2e_playwright/smoke.spec.ts`) passes locally with system Chrome and exercises `/models`, `/planner`, `/insights`, `/extensions`, and `/projects`; CI contains coverage/audit/Playwright/Redis/PostgreSQL/docs/VS Code/package jobs (not yet executed on GitHub).
- P04/P05 gate evidence is in `P04_P05_GATE.md`; **P06, P07, P08, and P09 are ACCEPTED locally** (2026-12-18; see `P06_GATE.md`, `P07_GATE.md`, `P08_GATE.md`, `P09_GATE.md`); **P10 gate passed locally** (2026-12-19, `P10_GATE.md`; acceptance pending explicit review); **P11 and P12 are ACCEPTED locally** (2026-12-19; see `docs/release/P11_ACCEPTANCE_REPORT.md`, `docs/release/P12_ACCEPTANCE_REPORT.md`); **P13 is VERIFIED LOCALLY** with explicit external blockers (`P13_GATE.md`). This includes persistent approvals/staged apply, memory isolation/deletion, workflow boards/gates/planning-only readiness, real Redis multi-instance proof, coverage/CI gates, CDP + Playwright browser smoke, and the credential-gated provider harness. Live external provider smoke/comparison with real credentials, GitHub Actions execution, PostgreSQL runtime, OS sandbox proof, independent pentest, staging deploy/rollback, and native desktop packaging remain unverified/unclaimed. No commit, tag, push, publish, or deploy was created. See `docs/architecture/current-state.md` and `CLEANUP_PLAN.md` for the current authoritative summary.
- Phase labels from the latest prompt map onto the existing gate history as: P06 audit/acceptance, P07 shell → existing P04, P08 auth → existing P05, P09 providers → existing P07, P10 router/quota → existing P08, P11 coding-agent → existing P09, P12 orchestration → existing P09/P10, P13 memory/index → existing P11, P14 benchmark/eval → existing P08/P13, P15 deployment → existing P14. Existing gate files remain authoritative.
- Docs site builds via `python scripts/build_docs_site.py` (34 pages) and fails on broken local links.
- Source archives include config examples, docs, and deployment examples; a local source install + mock gateway smoke test passed.
- Gateway default bind is loopback (`127.0.0.1`) per `ops.yaml.example` and docs; non-loopback requires server password (see `SPEC.md` / runbook).
- Gateway validates `Host`/`Origin` (`server.allowed_hosts`) and requires a local session + CSRF for mutations after first-account setup. See `SECURITY.md` and `docs/guides/production.md`.
- Desktop native `cargo check` remains blocked here by missing GTK/WebKit system libraries; source is formatted, sidecar bundles Studio/Data Hub resources, and Studio deep links use hash routes.

## Version labels

The Python package reports `0.1.0.dev1` (PEP 440). Desktop, VS Code, and Studio package manifests
currently say `0.1.0` because those toolchains use different version conventions. No release tag
or published artifact exists from this working tree. Align and bump every surface together when
you perform release engineering.

## Maturity by area (honest)

| Area | Status | Notes |
|------|--------|--------|
| Gateway (OpenAI-compatible + `/v1/ops/*`) | Beta | Mock providers first-class; real adapters depend on local keys/config |
| Routing, quotas, planning, verifier | Beta | Explain records, quota/forecast, gates, bounded retries/circuits, measured Router Lab; verification skips when no project test command configured (see `docs/guides/studio.md`) |
| Studio web UI | Beta | Acceptance checklist in `docs/guides/studio.md#acceptance-run`; Router Lab includes measured comparison, circuits, and decision attempts/retries |
| React web app (`apps/web`) | Beta, all documented routes service-backed | P04 design system/shell, P05 onboarding/auth, P08 `/quota`+`/router`, `/models`, P09 `/mission`+`/planner`, P10 workspace tab in `/session`, P11 `/memory`, P12 `/workflows`+`/insights`, `/extensions`; unused `ComingSoonPage.tsx` removed; classic Studio remains fallback |
| CLI (`ops ...`) | Beta | Managed service (`start/stop/status/logs`), doctor, keys, hub, `db upgrade/downgrade/current` |
| Database + `/api/v1` façade | Beta (P06) | Alembic round-trip and typed read façade verified; bounded run/approval mutations with replay-safe `Idempotency-Key` added; PostgreSQL runtime and repository cutover pending |
| Desktop (Tauri) | Source / best-effort | Host GTK/WebKit deps may block `cargo check`; see `docs/guides/desktop.md` |
| VS Code extension | Source / best-effort | Manual package/test documented |
| PWA / Android surfaces | Partial / experimental | Not validated as a release track here |
| Evaluation | Synthetic only | No-win result reported; no live sourced comparison published in repo |
| Packaging / release | Prepared, not tagged | No git tag/release created by automation here unless you do it |

## Production posture (what “production level” means here)

This repository targets **self-hosted, operator-run deployments** (single machine or small trusted network) with strong local defaults. It is **not** positioned as a multi-tenant SaaS without additional work (identity, isolation, backup/DR SLAs, compliance controls). See:

- `docs/final_conclusion.md`
- `docs/PROJECT_CONCLUSION_DETAILED.md`
- `docs/LIMITATIONS.md`
- `SECURITY.md`
- `docs/OPERATOR_RUNBOOK.md`

## How to verify quickly

```bash
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -e ".[dev]"
pytest -o addopts="" -q
ruff check . && ruff format --check .
mypy src/ops
node --test web/studio/tests/*.test.js
python scripts/build_docs_site.py
python scripts/preflight.py
```

## Known gaps (do not claim as done)

- P06–P09 are **ACCEPTED locally** (2026-12-18), and **P11/P12 are ACCEPTED locally** (2026-12-19). **P10 gate passed locally** and acceptance is pending explicit review; **P13 is VERIFIED LOCALLY** with explicit external blockers (`P13_GATE.md`).
- Provider layers enforce declared capabilities before network calls; live probes require admin + CSRF and real credentials for network providers. The credential-gated smoke harness is in place; provider-backed embedding adapters are wired to memory index/search and tested with the mock provider; live external smoke/embedding quality and a live availability dashboard remain pending/unverified.
- `/api/v1` has read resources plus bounded mutations (`POST /runs`, `POST /approvals/{id}/decision`) with SQLite-backed `Idempotency-Key` replay/conflict handling; full repository cutover and remaining façade mutations are pending.
- PostgreSQL is explicitly unsupported as application runtime (only Alembic migration smoke is verified via `scripts/check_postgres.py` and the CI `postgres` job). SQLite is the only verified runtime.
- Live provider smoke through real accounts requires real credentials and is not claimed in this environment.
- CI now includes coverage, `npm audit`, Playwright, Redis multi-instance, PostgreSQL migration smoke, docs build, VS Code, and package jobs (YAML validated locally), but GitHub Actions execution is unverified. Playwright smoke, coverage, docs, migration smoke, and prior Redis checks pass locally; Lighthouse is not part of CI.
- No published release artifacts/tags from this workspace state unless created by you.
- Desktop native builds require OS-specific toolchains not installed in many CI/dev containers.
- The React app has P04 shell, P05 auth/onboarding, P08 `/quota` + `/router`, `/models`, P09 `/mission` + `/planner`, P10 workspace tools in `/session`, P11 `/memory` (with provider embeddings), P12 `/workflows` + `/insights`, `/projects`, and `/extensions`. Documented routes are service-backed, but full parity with classic Studio account/settings depth is not claimed. See `docs/product/route-parity.md`.
- Medium-severity findings from the 2026-12-05 security review were closed locally during P06.2
  (member-list access, lockout behavior, PBKDF2 rehash, email validation, cookie/token defaults).
  This is not an external penetration test or security certification; residual limits are in
  `P06_GATE.md`.

## Where to look next

- Production checklist: `docs/guides/production.md`
- Operational steps: `docs/OPERATOR_RUNBOOK.md`, `docs/ACTION_PLAN.md`
- Studio flow: `docs/guides/studio.md`
- Router gate evidence: `P08_GATE.md`
- Workspace gate evidence: `P10_GATE.md`
- Memory gate evidence: `P11_GATE.md`
- Workflow gate evidence: `P12_GATE.md` (accepted locally)
- P13 QA/security evidence: `P13_GATE.md` (verified locally; external blockers listed)
- Canonical current state: `docs/architecture/current-state.md`; target: `docs/architecture/target-state.md`; cleanup plan: `CLEANUP_PLAN.md`
- Release steps: `docs/RELEASE_CHECKLIST.md`
- Security: `SECURITY.md`
