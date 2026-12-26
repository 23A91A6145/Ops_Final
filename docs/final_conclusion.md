# Final project conclusion — Ops (Adaptive Model Optimizer)

**Date:** 2026-12-20 (local verification on `/home/cherry/Ops/ops`)
**Tagline:** *Never stall at a free limit.*
**Status:** Beta — complete and locally verified for the supported scope; external blockers listed below.

This document is the authoritative project conclusion. It states what Ops is, what was built, where everything lives, how to run and test it, what is proven, what is not, and what to do next.

---

## 1. What Ops is

Ops is a local, OpenAI-compatible control layer for AI coding agents. Instead of hard-coding one model, it routes each step using:

- provider and model **quota** (from `limits.yaml`, never hardcoded in adapters),
- **deadlines** and estimated completion time,
- **privacy** rules (private patterns stay local / no-training),
- declared **capabilities** (tools, streaming, JSON, vision, embeddings, context, reasoning),
- **cost policy** (free-only, ask-before-paid, paid within a daily cap),
- **verification** results and measured Router Lab comparisons.

Every routing decision is recorded and explainable. All state, keys, and data stay on the local machine.

---

## 2. What was built (complete feature inventory)

| Area | Delivered capability | Where |
|---|---|---|
| Gateway | OpenAI-compatible `/v1/chat/completions`, `/v1/models`; `/v1/ops/*` product APIs; typed `/api/v1/*` reads plus idempotent run/approval mutations; SSE events; `/healthz` | `src/ops/gateway/` |
| Routing | Task classifier, cascading router, policy/consent gate, retry/backoff with `Retry-After`, circuit breaker, persisted explain records, measured Router Lab compare | `src/ops/router/`, `src/ops/gate/`, `src/ops/gateway/` |
| Providers | Mock provider; OpenAI-compatible adapters; capability contracts; model registry; keyring/encrypted secret store; SSRF-safe URL validation; live-probe separation | `src/ops/providers/`, `src/ops/config.py` |
| Quota & Data Hub | Local usage tracking, reset rules, forecasts/ETA labelled as estimates, quota maps, provenance-tracked local Data Hub seeds | `src/ops/quota/`, `src/ops/hub/`, `src/ops/data/` |
| Planning | p50/p90 deadline planner, cost gate, private-path classification, savings report | `src/ops/planner/`, `src/ops/gate/`, `src/ops/report/` |
| Agents | Typed orchestrator, approval state machine, staged apply with conflict-checked rollback, checkpoints/recovery, trace events | `src/ops/agents/`, `src/ops/handoff/`, `src/ops/tasks/`, stores |
| Verification | Allow-listed runner with timeout and bounded output, project verification checks, plugin/skill hooks | `src/ops/verifier/` |
| Workspace | Guarded file browse/read/edit/save, search, terminal, Git status/diff/stage/commit, clone/branch import, approval-gated destructive Git, saved-change rollback | `src/ops/agents/workspace.py`, `git_tools.py`, `workspace_history.py`, `src/ops/gateway/workspace_routes.py` |
| Projects | Create/import (Git URL or local path), list/archived toggle, overview, settings, archive/restore, delete preserving files; workspace-root isolation | `src/ops/project/`, `src/ops/gateway/project_routes.py` |
| Memory & index | Per-user/workspace/project memory with trust labels, retention, deletion, poisoning safeguards; ignore-aware FTS5 index; opt-in deterministic embeddings or provider-backed embeddings | `src/ops/memory/`, `src/ops/index/` |
| Workflows | Persisted SDLC boards, tasks, citations, approval gates, planning-only release-readiness (no deploy/publish) | `src/ops/workflows/`, `src/ops/gateway/workflow_routes.py` |
| Auth & accounts | First-run owner signup, HttpOnly sessions + CSRF, roles, workspaces, email verification, out-of-band password recovery/reset, audit trail, member/admin operations, account export (`ops.account-export.v1`, secret-redacting) | `src/ops/auth/`, `src/ops/gateway/studio.py` |
| Classic Studio | Full static UI at `/app/` with Mission Control, Session/Workspace, Memory, Workflows, Quota Map, Models & Providers, Router Lab, Planner, Insights, Extensions, Settings, Onboarding, PWA shell | `web/studio/` |
| React app | Vite/React/TS app at `/next/` with consolidated 20-route shell (Workspace, AI Intelligence, Operations, Utilities): `/`, `/projects`, `/workspace`, `/sessions`, `/tasks`, `/agents`, `/workflows`, `/optimizer`, `/models` (incl. admin key save/remove), `/providers`, `/benchmarks`, `/research`, `/usage`, `/activity`, `/memory`, `/settings` (server settings + export), `/security`, `/planner`, `/extensions`, `/onboarding`; legacy hash aliases; responsive desktop/mobile shell with custom controls, light/dark themes, favicons and zero console/overflow errors | `apps/web/`, `packages/{contracts,shared,sdk}` |
| CLI & service | `ops` commands for serving, managed background service, logs/doctor/status, keys, models, db migrations/backup/integrity/restore, hub, tasks, agents, memory, checkpoints, plan, forecast, private, report, eval, gate, auth, init/vars/files/index/context, purge, completion, update | `src/ops/cli/`, `src/ops/service.py` |
| Packaging & integrations | Linux source package + `SHA256SUMS`; Tauri desktop shell source; VS Code extension source/tests/packaged `.vsix`; PWA manifest/service worker; macOS/Windows packaging scripts (unverified on this host) | `scripts/`, `desktop/`, `extensions/vscode/` |
| Docs & evidence | README, product/architecture/API/guides, status/acceptance reports, phase gates P04–P13, daily log, docs site (34 pages), synthetic evaluation harness | `docs/`, root `*.md`, `eval/` |

---

## 3. Where things live (quick map)

- **Source:** `src/ops/` (Python), `apps/web/` (React), `packages/` (contracts/shared/sdk), `web/studio/` (classic UI), `extensions/vscode/`, `desktop/`.
- **Scripts:** `scripts/setup.sh`, `dev.sh`, `test.sh`, `lint.sh`, `live_auth_acceptance.py`, `live_lifecycle_acceptance.py`, `a11y_check.mjs`, `e2e_smoke.mjs`, `build_docs_site.py`, `preflight.py`, `check_postgres.py`, `package_linux.sh`.
- **Tests:** `tests/unit/`, `tests/chaos/`, `tests/e2e_playwright/`, `apps/web/src/test/`, `web/studio/tests/`, `extensions/vscode/test/`.
- **Runtime state:** `.ops/` — SQLite DBs (`auth.db`, `ops.db`, `data_hub.db`, `project_memory.db`, `workflows.db`), `index.sqlite`, `logs/`, `uploads/`, `memory/`, `checkpoints/`, `ops.pid`, DB backups. **Never commit.** Preserve or back up before cleanup.
- **Local config:** `ops.yaml`, `limits.yaml`, `provider_training.yaml`, `.env` (copied from `*.example`; gitignored).
- **Reports/packages:** `build/` (a11y/e2e/playwright/docs-site/load reports) and `dist/` (Linux source archive + `SHA256SUMS`) — generated, regenerable.
- **Documentation:** `README.md`, this file, `FINAL_ACCEPTANCE_REPORT.md`, `PROJECT_STATUS.md`, `docs/architecture/current-state.md`, `docs/api/reference.md`, `docs/guides/`, `docs/product/`, `docs/release/`, `P04_P05_GATE.md`–`P13_GATE.md`.

---

## 4. How to install, run, and use

### Install

```bash
cd /home/cherry/Ops/ops
bash scripts/setup.sh
```

Creates `.venv`, installs Python editable with `[dev]`, installs npm workspaces, and creates local `*.yaml` files from examples if absent.

### One-command launch

```bash
npm run open
```

Builds the React app, starts the managed mock gateway on `127.0.0.1:8787` if needed, verifies
`/next/` is reachable, and opens `http://127.0.0.1:8787/next/onboarding` when a display exists.
First run: create the owner account (password ≥ 10 characters); every documented flow is then
available from the React navigation.

### Run (offline mock provider — no keys needed)

```bash
.venv/bin/ops start --mock        # managed background gateway on 127.0.0.1:8787
.venv/bin/ops status
.venv/bin/ops logs --lines 50
.venv/bin/ops stop
```

Or foreground: `.venv/bin/ops serve --mock`.

- Classic Studio: **http://127.0.0.1:8787/app/**
- React app (built): **http://127.0.0.1:8787/next/** (run `npm run build:web` first)
- React dev server: `npm run dev` → **http://127.0.0.1:5173/next/** (also starts the mock gateway if needed)

### Run with real providers

```bash
cp ops.yaml.example ops.yaml     # edit providers.<name> (base_url, models, capabilities)
.venv/bin/ops keys set groq --from-env GROQ_API_KEY
.venv/bin/ops models refresh
.venv/bin/ops serve --config ops.yaml
```

Keys can also be saved or removed from classic Studio settings or React `/models` (admin/owner only; CSRF-protected; never returned to the browser).

### First use

1. Open `/next/onboarding` (or `/app/#/onboarding`) and create the owner account (password ≥ 10 chars).
2. On `/models`, review providers and (optionally) save provider keys.
3. On `/mission` or `/planner`, submit a task/plan; inspect decisions on `/router` or with `ops explain --last`.
4. Use `/projects`, `/session`, `/memory`, `/workflows`, `/quota`, `/insights`, `/settings` for the rest of the workspace.

### CLI and API

- CLI overview: `.venv/bin/ops --help`; each command supports `--help`.
- OpenAI-compatible base URL: `http://127.0.0.1:8787/v1` (placeholder API key; loopback).
- Product API: `/v1/ops/*`; typed façade: `/api/v1/*`; health: `/healthz`. Reference: `docs/api/reference.md`, `docs/guides/gateway.md`.
- Agent setup snippets: `docs/guides/connect-agents.md`.

---

## 5. How to test and verify

All from the repository root:

```bash
# Python
.venv/bin/pytest -q
.venv/bin/pytest -o addopts="" -q --cov=src/ops --cov-fail-under=80 -W error::ResourceWarning
.venv/bin/ruff check . && .venv/bin/ruff format --check . && .venv/bin/mypy src/ops

# Frontend
npm run typecheck && npm run lint
npm --prefix apps/web run test -- --run --coverage
npm run build:web
node --test web/studio/tests/*.test.js
npm --prefix extensions/vscode test

# Browser, accessibility, docs
npm run test:a11y
npm run test:e2e
PLAYWRIGHT_EXECUTABLE_PATH=/usr/bin/google-chrome npm run test:e2e:playwright
.venv/bin/python scripts/build_docs_site.py

# Isolated acceptance (disposable temp gateways, does not touch .ops)
.venv/bin/python scripts/live_auth_acceptance.py       # 15/15
.venv/bin/python scripts/live_lifecycle_acceptance.py  # 25/25

# Environment, audit, packaging
.venv/bin/python scripts/preflight.py
npm audit --audit-level=high && npm audit --omit=dev --audit-level=high
OPS_PACKAGE_MODE=source bash scripts/package_linux.sh && (cd dist && sha256sum -c SHA256SUMS)
```

### Latest verified results (2026-12-21)

- Python: **448 passed, 1 skipped**, **84.18%** coverage (`-W error::ResourceWarning`), threshold 80%.
- Ruff check/format: **491 files**; mypy: **158 source files** — pass; Alembic head `0003_optimizer_evaluations`.
- Web: **59 tests / 12 files**, coverage **66.69%** statements / **56.06%** branches / **64.76%** functions / **66.99%** lines; typecheck, lint, build pass.
- Studio **31** tests; VS Code **6** tests; docs site **34** pages.
- Accessibility/overflow: **82** authenticated combinations, **0** violations/overflow (prior local run).
- CDP smoke **12** steps; Playwright system-Chrome smoke **1** passed.
- Isolated live auth/account journey **15/15**; full isolated lifecycle **25/25**.
- `npm audit`: **0** vulnerabilities (full and production).
- Linux source package rebuilt; `SHA256SUMS` verified `OK`.
- **UI/UX completion pass (2026-12-20):** removed the boot-time 401 session probe and fixed the missing favicon (zero console/network errors across all routes); replaced stale `P05`/scaffold/"classic Studio" copy on React pages with standalone flows; rebuilt Home as a welcome + status + quick-links dashboard; added consistent custom selects/checkboxes, toast labels, user-menu accessibility label, mobile icon actions, drawer polish, scrollable-region focus, themed backgrounds/shadows/scrollbars, inline SVG favicons, and date formatting through shared `formatDateTime`; added Task-board empty-state CTA and cleaned Extensions/Insights empty states.
- **Final launch/navigation polish (2026-12-20):** removed the last React UI links and command-palette action pointing to classic Studio (classic remains directly reachable at `/app/`), corrected the Projects workflows description, added `npm run open` (`scripts/open.sh`) for build + managed mock gateway + reachability check + browser launch, and removed the Vitest config loader warning.
- **Sidebar/mobile/layout cleanup (2026-12-20):** removed the cluttered desktop sidebar bottom block and mobile drawer theme footer, compacted the footer (single line on mobile, command-palette button on larger screens), hid zero alert badges, raised the mobile drawer above toasts, switched stat cards to wrapping values with a compact two-column mobile grid, fixed Home's Session tile to avoid awkward email wrapping, and corrected the Home Workflows quick-link description. Re-verified: web 45/45 tests, typecheck/lint/build, 58 authenticated a11y combos / 0 violations/overflow, CDP 12 steps, Playwright 1 passed, and visual desktop/mobile screenshot review.

---

## 6. What is proven vs. not claimed

### Proven on this host

- The application installs, starts, serves both UIs, authenticates users, and completes full flows against the mock provider and a local OpenAI-compatible stub.
- All local quality gates above pass on the current worktree.
- The complete user journey — signup → onboarding → projects/files → keys/models/probe → plan → task → agent approval/resume → rollback → verify → memory/index → workflows → quota → reports → account export → auth reset → restart persistence — passes **25/25** in isolation.
- The auth/account journey passes **15/15**, including out-of-band recovery and restart persistence.
- Linux source package builds and checksums verify.

### Not verified / external blockers (not claimed)

- **Live external providers and embedding quality:** require credentials; the committed evaluation is synthetic/mock only and **does not show a win over best-single**.
- **GitHub Actions:** workflows are configured but have not been executed on GitHub for this local worktree.
- **PostgreSQL application runtime:** only Alembic migration smoke was verified on ephemeral `postgres:16-alpine`; SQLite is the supported runtime.
- **Desktop native installers:** Tauri source exists; local `cargo check` is blocked by missing system libraries (`cairo`, GTK/webkit) and no signed installers were produced.
- **Security certification:** no independent penetration test, exhaustive IDOR audit, or OS-level sandbox proof; the allow-listed runner is not an OS sandbox.
- **Deployment/release:** no staging deployment/rollback, release tag, publish, DOI, or public posting; these require explicit owner approval.
- **Platforms:** Linux is verified; macOS/Windows scripts are unverified here; `mobile/` is an empty placeholder.

---

## 7. Final verdict

Ops is a **complete, runnable, locally verified beta** for the scope described above. Every supported feature is implemented and backed by executable tests and acceptance evidence, and every unsupported or external item is explicitly labelled rather than claimed. The repository is clean of build caches and has a final README and conclusion; it is ready for local use and evaluation, and for the external next steps below.

### Recommended next steps (in order)

1. Use it locally: `bash scripts/setup.sh`, create an owner account, save provider keys, run a real task.
2. Run a live 10–20 task evaluation with your own provider keys and compare against a fixed baseline; update claims with measured data.
3. Run the CI workflow on a clean clone/GitHub and record results.
4. Install Tauri system dependencies and build/sign desktop installers if desktop distribution is needed.
5. Consider a staging deploy/rollback drill and an independent security review before declaring production-ready.
6. Only after explicit approval: commit, tag, publish, or deploy.


## Redevelopment Phase 2 addendum (2026-12-21)

- Consolidated navigation into Workspace, AI Intelligence, Operations, and Utilities with 20 routes and legacy redirects (`/mission→/tasks`, `/session→/sessions`, `/quota→/usage`, `/router→/optimizer`, `/insights→/activity`).
- Added service-backed Workspace, Agents, Providers, Benchmarks, Research, and Security pages; rebuilt Home on real dashboard/project/auth/version data; kept classic `/app` available.
- Fresh local evidence: web **52 tests / 12 files** (coverage 66.3/55.21/64.29/66.6), typecheck/lint/build pass, a11y **82 combinations / 0 violations/overflow**, Playwright system-Chrome smoke **1 passed**.
- Remaining blockers unchanged: live provider credentials/quality, external CI/pentest/PostgreSQL runtime, OS sandbox, staging deploy, native desktop packaging. No commit/tag/push/publish/deploy performed.
