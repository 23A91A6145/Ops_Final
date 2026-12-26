# Ops — Adaptive Model Optimizer

**Never stall at a free limit.** Ops is a local, OpenAI-compatible control layer for AI coding agents. It routes each step across the models and providers you already have access to — using quota, deadline, privacy, declared capabilities, and verification results — while keeping keys, data, and decisions on your machine.

**Status:** local beta (Phase 12 complete, verified locally on 2026-12-22). The application is complete, installable, packaged, and runnable for the supported scope described below.
- **Local beta:** **READY**
- **Controlled staging:** **CONDITIONAL** (requires live provider validation, remote CI verification, and staging soak testing)
- **Public production:** **NOT READY** (external verification items are listed explicitly under [Known limitations](#known-limitations-and-external-blockers) and are not claimed)

---

## What Ops does

- **Gateway:** OpenAI-compatible endpoints (`/v1/chat/completions`, `/v1/models`) plus product APIs under `/v1/ops/*` and a typed `/api/v1/*` façade, with SSE event streams.
- **Adaptive routing:** classifies each task, applies free/paid/private policy, quota and deadline pressure, circuit breakers, retries, and persists an explanation for every decision (`ops explain`).
- **Quota and forecasting:** provider limits come from `limits.yaml`, usage is tracked locally, and exhaustion/ETA forecasts are labelled as estimates (`ops quota`, `ops forecast`, React `/quota`).
- **Agents, history, diffs, and verification:** typed orchestrator plans bounded steps, pauses for approval on risky actions, records persistent trace events and workspace history, provides unified/side-by-side `DiffViewer` review with explicit rollback preview and `confirm: true` protection, and executes allow-listed checks inside a **default-on, fail-closed `bubblewrap` (`bwrap`) OS sandbox** (network off, POSIX `rlimit`, safe env, no silent fallback) (`ops agent`, `ops verify`, React `/tasks`).
- **Workspace tools:** guarded file read/write, search, sandboxed terminal (network off), Git status/diff/stage/commit/clone with repository hooks and `fsmonitor` disabled (`core.hooksPath=/dev/null`, `core.fsmonitor=false`), approval-gated destructive operations, and rollback (`React /workspace`, `/sessions`, classic Studio Session).
- **Research & Data Hub:** hardened SSRF-safe `HttpFetcher` (`http`/`https` only, redirect blocking/validation, DNS/private/loopback/IPv4-mapped IPv6 blocking, bounded streaming, `ETag`/`Last-Modified` sidecar cache with TTL & LRU eviction, header stripping & secret redaction), read-only global-catalog APIs (`/v1/ops/hub/{sources,stale,provenance/{model},runs}`), and automated seed-data validation (`0 errors, 31 honest warnings`).
- **Projects, memory, workflows, planner, insights:** workspace-scoped projects (create/import/archive/restore/delete preserving files), project memory with FTS5 index and opt-in provider embeddings, persisted SDLC workflows with planning-only release readiness, deadline planning, redacted analytics, and account export.
- **Local accounts:** first-run owner signup, sessions via HttpOnly cookie + CSRF, roles (owner/admin/developer/viewer), email verification and out-of-band password recovery (`ops auth`), workspace isolation, audit trail.
- **Surfaces:** React app at `/next/`, classic Studio at `/app/`, CLI (`ops`), Python SDK/contracts, VS Code extension, Tauri desktop shell source, PWA manifest/service worker, and Linux source package.
- **Providers:** built-in mock provider for offline work and tests; OpenAI-compatible providers configured in `ops.yaml` with server-side capability checks and keys stored in the OS keyring or encrypted fallback.

---

## Current verified snapshot

| Gate | Result (latest local run — through Phase 12) |
|---|---|
| Python tests (host kernel) | **526 passed, 1 skipped**, **84.55%** coverage with `-W error::ResourceWarning` |
| Python lint / format / types | ruff check + format **504 files**; mypy **161 source files** — pass |
| Web tests | **69 passed / 13 files** (`npm --prefix apps/web run test -- --run`) |
| Web typecheck / lint / build | pass (`npm run typecheck`, `npm run lint` 0 errors / 1 pre-existing warning, `npm run build:web`) |
| Studio tests | **31** passed |
| VS Code extension tests | **6** passed (`.vsix` 18 KB, 10 clean entries) |
| Docs site build | **34** pages |
| Accessibility / overflow | **82** authenticated page/width combinations, 0 violations, 0 overflow |
| CDP browser smoke | **12/12** steps passed |
| Playwright E2E (system Chrome) | `smoke.spec.ts` (**1 passed**) + `mission_history.spec.ts` (**1 passed** solo; `workers: 1`) |
| Live isolated auth/account journey | **15/15** passed |
| Live isolated full lifecycle (live `bwrap`) | **25/25** passed |
| Manual operator smoke test | **9/9 PASS** (install docs, health, auth, mock task, diff/approval, sandbox verify, log/secret check, restart persistence, archive checksum) |
| Eval smoke (`--suite smoke --mock`) | `status: pass` (`.ops/eval/smoke_7.json`, synthetic/mock only) |
| Data Hub seed audit | **0 errors, 31 honest warnings** (no dates or scores fabricated) |
| Security & dependency scans | `pip-audit` (69 pkgs) **0 vulns**; `npm audit --audit-level=high` **0 vulns**; Bandit (`-ll`) **0 high**; secret scan (905 files) **0 hits** |
| SQLite backup / integrity / restore | **39 tables** matched on disposable copy, integrity `ok`, Alembic head `0003_optimizer_evaluations` |
| Local mock ASGI benchmark (100 req, 10×10) | `/healthz` **452.3 RPS** (p50 `18.80ms`, p95 `30.02ms`, p99 `31.12ms`); `/v1/models` **422.0 RPS** (p50 `20.24ms`, p95 `31.93ms`, p99 `33.09ms`) |
| Packaging (Linux source archive) | `dist/ops-0.1.0.dev1-linux-x86_64.tar.gz` (**729,946 bytes**), SHA256 `618fb8d4d80c0f2921d39819f3dbef39f924aa8b699c084d5c8e7f9d41636e75`, `SHA256SUMS` `OK`, content **CLEAN** |

Authoritative evidence: `FINAL_ACCEPTANCE_REPORT.md`, `IMPLEMENTATION_STATUS.md`, `TESTING_AND_QUALITY_REPORT.md`, `SECURITY_REVIEW.md`, `PROVIDER_SUPPORT_MATRIX.md`, `ARCHITECTURE_DECISIONS.md`, and `docs/daily_log.md`. Operator guides: `docs/INSTALLATION.md`, `docs/TROUBLESHOOTING.md`, `docs/OPERATOR_RUNBOOK.md`, and `docs/RELEASE_CHECKLIST.md`. The committed evaluation result is **synthetic/mock only and does not show a win over best-single**.

---

## Quick start

### Prerequisites

- Python **3.12–3.14** with `venv`/`pip`
- Node.js **>= 20.19** and npm
- Linux is the verified host OS (Ubuntu-class); macOS/Windows scripts exist but are not verified on this host
- Optional: Google Chrome/Chromium for browser smoke tests; Docker for PostgreSQL migration smoke; Rust/Tauri system libraries for desktop builds

### 1. Install

From the repository root (`/home/cherry/Ops/ops` on this machine):

```bash
bash scripts/setup.sh
```

This creates `.venv`, installs the Python package in editable mode with dev extras, installs npm workspaces, and copies `ops.yaml.example`, `limits.yaml.example`, and `provider_training.yaml.example` to their local `*.yaml` files if absent.

Manual equivalent:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -e ".[dev]"
npm install
cp ops.yaml.example ops.yaml
cp limits.yaml.example limits.yaml
cp provider_training.yaml.example provider_training.yaml
```

### One-command launch (recommended)

```bash
npm run open
```

Builds the React app, starts the managed mock gateway on `127.0.0.1:8787` if it is not already healthy, verifies `/next/` responds, and opens `http://127.0.0.1:8787/next/onboarding` in your browser when a desktop display is available. On a headless host, open the printed URL manually. Create the owner account there (password ≥ 10 characters), then use the left navigation for Models, Mission, Projects, Workflows, Session, Memory, Quota, Router, Planner, Insights, Extensions, Settings, and Account.

### 2. Run with the offline mock provider (no keys needed)

```bash
# Option A: foreground gateway
.venv/bin/ops serve --mock

# Option B: managed background service
.venv/bin/ops start --mock
.venv/bin/ops status
.venv/bin/ops logs --lines 50
.venv/bin/ops stop
```

Open **http://127.0.0.1:8787/app/** for classic Studio, or **http://127.0.0.1:8787/next/** for the React app when it has been built (`npm run build:web`).

### 3. Run the React dev server (Vite) with the managed gateway

```bash
npm run dev
```

`npm run dev` runs `bash scripts/dev.sh`, which creates missing local configs from the committed examples (`scripts/ensure-local-config.sh`, never overwriting existing files), starts `ops start --mock` on port `8787` if no healthy gateway is listening, waits for `/healthz`, and starts Vite on `http://127.0.0.1:5173/next/`. Ctrl-C stops both if `dev.sh` started the gateway. For a production-like local launch with the built app, use `npm run open` instead.

- `npm run dev:web` starts Vite only (expects a gateway on port 8787; warns clearly if `OPS_GATEWAY_URL`/default gateway is unreachable). If the gateway becomes unreachable while Vite runs, the proxy logs one actionable message with the start command.
- `npm run health` probes gateway `/healthz`, `/v1/ops/version`, built `/next/`, and the Vite dev server `/next/`; it exits non-zero with a hint if the gateway is not healthy.
- Override ports with `OPS_PORT` (gateway) and `OPS_WEB_PORT` (Vite).
- A second `ops start` detects an already healthy unmanaged gateway, reports it, and never duplicates or kills it.
- Local `ops.yaml`, `limits.yaml`, and `provider_training.yaml` are gitignored; edit them after first creation. Startup scripts fail with clear guidance if a port is occupied or a gateway cannot start.

### 4. Use real providers

```bash
cp ops.yaml.example ops.yaml
# edit providers.<name> in ops.yaml (base_url, models, capability flags)
.venv/bin/ops keys set groq --from-env GROQ_API_KEY
.venv/bin/ops keys list
.venv/bin/ops models refresh
.venv/bin/ops serve --config ops.yaml
```

Keys can also be saved/removed from classic Studio settings or React `/models` (admin/owner, CSRF-protected, never returned to the browser). Keys are never written to SQLite or repository files; the OS keyring is used, with an encrypted fallback unlocked by `OPS_KEYSTORE_PASSWORD`.

---

## How to use

### Browser surfaces

| Surface | URL | Purpose |
|---|---|---|
| React app | `/next/` (dev `http://127.0.0.1:5173/next/`) | 20 routes grouped as Workspace (`/`, `/projects`, `/workspace`, `/sessions`, `/tasks`, `/agents`, `/workflows`), AI Intelligence (`/optimizer`, `/models`, `/providers`, `/benchmarks`, `/research`), Operations (`/usage`, `/activity`, `/memory`, `/settings`, `/security`), Utilities (`/planner`, `/extensions`, `/onboarding`); legacy `/mission,/session,/quota,/router,/insights` redirect |
| Classic Studio | `/app/` | Full-featured fallback UI: Mission Control, Workspace/Session, Memory, Workflows, Quota, Models & Providers, Router Lab, Planner, Insights, Extensions, Onboarding, Settings |

First run: open `/next/onboarding` or `/app/#/onboarding`, create the owner account (password ≥ 10 characters), then add providers on `/models` (React or classic Studio).

### CLI (`ops`) overview

Run `.venv/bin/ops --help` or `ops <command> --help`. Main command groups:

| Area | Commands |
|---|---|
| Service | `serve`, `start`, `stop`, `restart`, `status`, `logs`, `doctor`, `version`, `update` |
| Configuration & keys | `keys` (`set`/`list`/`remove`), `models` (`list`/`refresh`/`probe`), `db` (`upgrade`/`downgrade`/`current`/`backup`/`integrity-check`/`restore`), `auth` (`status`/`reset`) |
| Product workflows | `init`, `vars`, `files`, `index`, `context`, `task`, `agent`, `checkpoint`, `memory`, `plan`, `forecast`, `private`, `verify`, `explain`, `report`, `gate` |
| Quota & hub | `quota`, `smoke`, `hub` (`catalog`/`limits`/`bench`/`priors`/`show`/`stale`) |
| Evaluation & maintenance | `eval`, `purge`, `completion` |

Common commands:

```bash
ops init --root .
ops index build --root .
ops task submit "Fix the failing upload test" --root .
ops explain --last
ops verify --root . --check test
ops plan "Ship the retry fix" --deadline 2026-12-21T09:00
ops quota
ops hub show mock/strong
```

### API

- OpenAI-compatible: `POST /v1/chat/completions`, `GET /v1/models` (base URL `http://127.0.0.1:8787/v1`; API key is a non-empty placeholder for local clients).
- Product API: `/v1/ops/*` (tasks, agents, memory, workflows, projects, quota, router lab, settings, account export, auth, SSE events, plus read-only global-catalog Data Hub endpoints `/v1/ops/hub/{sources,stale,provenance/{model},runs}`).
- Typed façade: `/api/v1/*` (paginated/filterable reads plus idempotent `POST /api/v1/runs` and `POST /api/v1/approvals/{id}/decision`).
- Health: `GET /healthz`. Errors use problem+json/structured error payloads.

Full reference: `docs/api/reference.md` and `docs/guides/gateway.md`. Agent connection snippets (OpenCode, Cline, Continue, Aider): `docs/guides/connect-agents.md`.

### Desktop, VS Code, packaging

```bash
# Tauri desktop shell (source; needs system webview/GTK libs)
cd desktop && npm install && npm run dev

# VS Code extension
cd extensions/vscode && npm install && npm test && npm run package

# Linux source package
OPS_PACKAGE_MODE=source bash scripts/package_linux.sh
(cd dist && sha256sum -c SHA256SUMS)
```

The packaged VS Code extension is at `extensions/vscode/ops-adaptive-model-optimizer-0.1.0.vsix`. Guides: `docs/guides/desktop.md`, `docs/guides/vscode.md`, `docs/guides/remote.md`.

---

## Where things live

| Path | Contents |
|---|---|
| `src/ops/` | Python package: gateway, router, providers, quota, verifier, agents, planner, memory, workflows, projects, auth, CLI, stores |
| `apps/web/` | React + Vite + TypeScript app (`/next`), tests, coverage config |
| `packages/` | `@ops/contracts` (types + API paths), `@ops/shared` (utilities), `@ops/sdk` (typed client) |
| `web/studio/` | Classic Studio static app (vanilla JS, PWA shell, 31 node tests) |
| `extensions/vscode/` | VS Code extension source, tests, packaged `.vsix` |
| `desktop/` | Tauri shell (`src-tauri`, UI, sidecar build script) |
| `scripts/` | Setup, dev, test, lint, acceptance, packaging, docs build, performance and DB checks |
| `tests/` | Python unit/integration/chaos tests, Playwright smoke (`tests/e2e_playwright/`) |
| `migrations/` | Alembic migrations for the SQLite schema |
| `docs/` | Architecture, API, guides, product specs, release evidence, history |
| `eval/`, `data_hub/`, `fixtures/` | Synthetic evaluation harness, local Data Hub seeds, test fixtures |
| `*.md` (root) | README, status/acceptance reports, gates (`P04`–`P13`), cleanup/debt registers |
| `.ops/` | Local runtime state (SQLite DBs, WAL, logs, uploads, memory, checkpoints, backups, `ops.pid`) — **never commit** |
| `ops.yaml`, `limits.yaml`, `provider_training.yaml`, `.env` | Local configuration (gitignored; start from `*.example`) |

State and logs live under `.ops/`. Uploaded files and tool output are treated as untrusted data. To remove only specific generated artifacts, see [Maintenance and cleanup](#maintenance-and-cleanup).

---

## Testing and verification

Run everything from the repository root.

```bash
# Full Python suite
.venv/bin/pytest -q

# Coverage gate (80%)
.venv/bin/pytest -o addopts="" -q --cov=src/ops --cov-fail-under=80 -W error::ResourceWarning

# Lint, format, types, frontend typecheck/lint
bash scripts/lint.sh

# Studio, web, and CDP e2e tests
bash scripts/test.sh

# Individual frontend checks
npm run typecheck
npm run lint
npm run test -w @ops/web
npm --prefix apps/web run test -- --run --coverage
npm run build:web

# Browser, accessibility, docs, extension
npm run test:a11y
npm run test:e2e
PLAYWRIGHT_EXECUTABLE_PATH=/usr/bin/google-chrome npm run test:e2e:playwright
node --test web/studio/tests/*.test.js
npm --prefix extensions/vscode test
.venv/bin/python scripts/build_docs_site.py

# End-to-end acceptance on disposable temp gateways (no persistent state touched)
.venv/bin/python scripts/live_auth_acceptance.py       # 15/15
.venv/bin/python scripts/live_lifecycle_acceptance.py  # 25/25

# Environment preflight and dependency audit
.venv/bin/python scripts/preflight.py
npm audit --audit-level=high
npm audit --omit=dev --audit-level=high

# Optional PostgreSQL migration smoke (needs Docker; runtime is SQLite-only)
OPS_TEST_POSTGRES_URL=postgresql+psycopg://ops:ops@127.0.0.1:55432/ops \
  .venv/bin/python scripts/check_postgres.py

# Package and verify checksum
OPS_PACKAGE_MODE=source bash scripts/package_linux.sh
(cd dist && sha256sum -c SHA256SUMS)
```

The isolated acceptance scripts spawn temporary gateways on free ports with disposable configuration/DBs and a local OpenAI-compatible stub provider, so they do not modify your `.ops/` data. `scripts/live_provider_smoke.py` is credential-gated and reports `SKIPPED_UNCONFIGURED` when keys are absent.

Additional testing guidance: `docs/guides/testing.md`, `docs/guides/full-acceptance.md`, `docs/progress/TEST_RESULTS.md`, `FINAL_ACCEPTANCE_REPORT.md`.

---

## Maintenance and cleanup

Generated and cache artifacts are gitignored and safe to remove at any time:

```bash
rm -rf .pytest_cache .mypy_cache .ruff_cache .coverage apps/web/coverage \
       desktop/src-tauri/target build/linux
find . -type d -name __pycache__ -not -path "./.venv/*" -not -path "*/node_modules/*" -prune -exec rm -rf {} +
```

Do **not** delete `.ops/` unless you intend to erase local accounts, tasks, memory, workflows, uploads, and logs. To purge selected state by domain, use `ops purge --help`. Back up before destructive changes (`ops db backup` or a copy of `.ops/`). `build/` and `dist/` are regenerated reports/packages; `apps/web/dist/` is required only to serve the built React app at `/next/` without Vite.

### Reset all local accounts, sessions, and saved provider keys

This returns auth to first-run state without touching projects, memory, workflows, tasks, or backups:

```bash
.venv/bin/ops stop
# optional safety copy (or use: .venv/bin/ops db backup)
cp -a .ops/auth.db /home/cherry/ops-backups/auth-$(date -u +%Y%m%dT%H%M%SZ).db
.venv/bin/ops purge --auth --yes          # deletes .ops/auth.db (+ -wal/-shm)
for p in $(.venv/bin/ops keys list | awk '$2=="SET"{print $1}'); do
  .venv/bin/ops keys remove "$p"
done
.venv/bin/ops start
.venv/bin/ops auth status                 # -> {"enabled": true, "has_users": false, "users": 0}
```

Then open `/next/onboarding` (or `/app/#/onboarding`; React dev: `http://127.0.0.1:5173/next/onboarding`) and create the first owner account. Forgot/reset password: use "Forgot password?" in the UI, then run `.venv/bin/ops auth reset --email <email>` locally (creates the account as owner if it does not exist, otherwise replaces the password and revokes sessions; omit `--password` to enter it without echo). Provider keys are never stored in `.ops/auth.db`; remove them only with `ops keys remove <provider>`.

---

## Configuration

- `ops.yaml` — server host/port/password, allowed hosts, service timeouts, auth policy, mode/caps, privacy patterns, quota refresh, provider definitions (from `ops.yaml.example`).
- `limits.yaml` — per-provider/model request/token limits and reset rules (from `limits.yaml.example`).
- `provider_training.yaml` — provider training/privacy notes (from `provider_training.yaml.example`).
- `.env` — optional environment variables for provider keys and `OPS_KEYSTORE_PASSWORD` (from `.env.example`); never committed.
- Environment overrides: `OPS_PORT`, `OPS_WEB_PORT`, `OPS_GATEWAY_URL`, `OPS_SERVER_PASSWORD`, `OPS_KEYSTORE_PASSWORD`, `OPS_TEST_POSTGRES_URL`, `PLAYWRIGHT_EXECUTABLE_PATH`.

The gateway binds to `127.0.0.1` by default; binding to a non-loopback address requires a password and secure-cookie settings. See `docs/guides/production.md`, `docs/guides/secrets.md`, and `docs/guides/remote.md`.

---

## Security and privacy

- Local-first storage; provider keys live in the OS keyring or encrypted fallback (`SecretStore` atomic `0o600` writes), never in the repo, SQLite, logs, or exports.
- HttpOnly session cookies, CSRF tokens for mutations, role checks (`viewer`/`developer`/`admin`/`owner`), workspace isolation, bounded `MemoryRateLimiter` (`max_keys=10_000` with expired-key pruning), and audit records.
- Private patterns force local/no-training routing; paid spend requires explicit mode/consent and daily cap; estimates/forecasts are labelled.
- **OS sandbox (default-on, fail-closed):** `Verifier.run` executes allow-listed checks inside `bubblewrap` (`bwrap`) with workspace-scoped binds, network disabled (`allow_network=False`), POSIX `rlimit` caps, stripped environment, isolated `TMPDIR`, and venv `PATH` preservation. When `bwrap` namespaces are unavailable, execution fails closed (`sandbox_status='unavailable'`) with no silent fallback.
- **Git hardening:** `GitWorkspace` disables repository hooks and `fsmonitor` (`-c core.hooksPath=/dev/null -c core.fsmonitor=false`, `GIT_CONFIG_NOSYSTEM=1`).
- **Rollback safety:** agent-applied workspace changes record history and require an explicit rollback preview and `confirm: true` before restoring files.
- **Research fetcher & XML hardening:** `HttpFetcher` enforces `http`/`https` only, no embedded credentials, `follow_redirects=False` by default, SSRF/DNS/private/loopback/IPv4-mapped IPv6 blocking, bounded streaming, real `ETag`/`Last-Modified` sidecar cache with TTL/LRU eviction, header stripping, and secret redaction. XML ingestion and uploads reject `<!DOCTYPE`/`<!ENTITY` declarations (with a 5 MB cap on XML uploads).
- Requests and tool output are untrusted data; shell execution is restricted to the verifier/workspace boundary.
- `SECURITY.md`, `SECURITY_REVIEW.md`, `docs/guides/secrets.md`, `SECURITY_GAP_ANALYSIS.md`, and `docs/security/` document the posture and residual risks.

Residual risks & external requirements: socket-level IP pinning in `HttpFetcher` (best-effort post-connect peer-IP check only), `gitleaks`/`semgrep` not installed locally, no independent penetration test, and no formal security certification.

---

## Troubleshooting

| Symptom | Fix |
|---|---|
| `ops start` says port is in use | Check `ops status`; a healthy unmanaged gateway is reused/reported, not duplicated. Stop the other process or change `OPS_PORT`/`server.port`. |
| `config file not found` | Use an existing path or copy `ops.yaml.example` to `ops.yaml`; paths resolve from the working directory. |
| Missing provider key / 401 from a provider | `ops keys set <provider> --from-env <ENV_VAR>`, then `ops models refresh`. |
| Frontend cannot reach API | Start gateway on 8787 or set `OPS_GATEWAY_URL`; `npm run dev` starts both. |
| `setup.sh`/`lint.sh` missing venv or node_modules | Run `bash scripts/setup.sh`. |
| Forgot local password | Out-of-band local recovery: `ops auth reset --email <email>` (or use the Studio "Forgot password?" note). |
| Desktop `cargo check` fails on missing `cairo`/GTK/webkit | Install the Tauri system dependencies listed in `docs/guides/desktop.md`; not a Python/Node application defect. |
| Cloudflare/remote access | Use `docs/guides/remote.md`; do not expose the loopback port directly without TLS/password. |

More: `docs/guides/troubleshooting.md`, `docs/FAQ.md`, `docs/SUPPORT.md`, `docs/guides/quickstart.md`.

---

## Known limitations and external blockers

These items are **not claimed as verified** on this machine:

- **Live external providers:** all 9 provider keys currently report `MISSING` (`ops keys list`). Real provider calls, quotas, embedding quality, and measured comparison need operator credentials; tests use the mock provider and local stub transports. The committed evaluation is synthetic/mock only and shows no win over best-single.
- **Stale provider-limit records:** 12 records in `limits.yaml` / seed data are flagged stale (31 total honest warnings from `validate_hub_seed`, 0 errors). No dates or quotas were fabricated.
- **GitHub Actions & `bwrap` CI runner compatibility:** workflow YAML covers lint/test/coverage/audit/Playwright/Redis/PostgreSQL/docs/VS Code/package jobs, but has not been executed on GitHub for this local worktree. Hosted Ubuntu 24.04 AppArmor restricts unprivileged user namespaces; empirical restricted-namespace testing confirms `Verifier.run` fails closed (`3 failed, 10 passed, 3 skipped`).
- **PostgreSQL runtime:** Alembic migration smoke passes on ephemeral `postgres:16-alpine`; the application runtime is SQLite-only.
- **Production load & soak testing:** only an in-process local mock ASGI benchmark has been run; it does not represent production capacity.
- **Desktop installers:** Tauri source exists; local `cargo check` is blocked by missing system libraries (`cairo`, GTK/webkit) and no signed native installers were produced.
- **Security hardening:** socket-level IP pinning in `HttpFetcher` remains a residual risk (best-effort post-connect check is active); `gitleaks` and `semgrep` are not installed on `PATH`; no independent pentest or formal security certification has been performed.
- **Deployment/release:** no staging deploy/rollback, release tag, publish, DOI, or GitHub push has been performed; those require explicit approval and a configured remote.
- **API façade:** `/api/v1` provides typed reads plus bounded idempotent run/approval mutations; remaining façade mutations and physical entity cutover are pending.
- **Classic Studio fallback:** classic Studio remains directly reachable at `/app/` for backward compatibility, while the React app at `/next/` is the primary complete flow. React pages no longer link out to classic Studio.
- **Platforms:** Linux is verified; macOS/Windows packaging scripts exist but are unverified here. `mobile/` is an empty placeholder (not implemented).

See `docs/LIMITATIONS.md`, `TECHNICAL_DEBT.md`, `REMAINING_WORK.md`, and `FINAL_ACCEPTANCE_REPORT.md` for the full registers.

---

## Documentation map

- **Start here:** `README.md` (this file), `docs/INSTALLATION.md`, `docs/TROUBLESHOOTING.md`, `docs/final_conclusion.md`
- **Current state & evidence:** `FINAL_ACCEPTANCE_REPORT.md`, `IMPLEMENTATION_STATUS.md`, `TESTING_AND_QUALITY_REPORT.md`, `SECURITY_REVIEW.md`, `PROVIDER_SUPPORT_MATRIX.md`, `ARCHITECTURE_DECISIONS.md`, `PROJECT_STATUS.md`, `P13_GATE.md`, `docs/daily_log.md`
- **Architecture:** `docs/architecture/README.md`, `docs/architecture/system-context.md`, `docs/architecture/components.md`, `docs/architecture/api-boundaries.md`, `docs/architecture/target-state.md`, `docs/decisions/`
- **API & guides:** `docs/api/reference.md`, `docs/guides/studio.md`, `docs/guides/gateway.md`, `docs/guides/providers.md`, `docs/guides/provider-onboarding.md`, `docs/guides/agents.md`, `docs/guides/routing.md`, `docs/guides/data_hub.md`, `docs/guides/deadline.md`, `docs/guides/desktop.md`, `docs/guides/vscode.md`, `docs/guides/remote.md`, `docs/guides/production.md`, `docs/guides/full-acceptance.md`
- **Product:** `PRD.md`, `SPEC.md`, `docs/product/feature-matrix.md`, `docs/product/route-parity.md`, `docs/product/acceptance-criteria.md`, `docs/product/roadmap.md`, `docs/product/mvp-scope.md`
- **Operations:** `docs/INSTALLATION.md`, `docs/TROUBLESHOOTING.md`, `docs/OPERATOR_RUNBOOK.md`, `docs/RELEASE_CHECKLIST.md`, `docs/guides/secrets.md`, `deployment/README.md`, `SECURITY.md`
- **Quality & gates:** `P04_P05_GATE.md` … `P13_GATE.md`, `docs/progress/TEST_RESULTS.md`, `docs/release/QUALITY_GATES.md`, `docs/release/P11_P13_EVIDENCE_MATRIX.md`, `CLEANUP_PLAN.md`, `TECHNICAL_DEBT.md`, `REMAINING_WORK.md`
- **Research/business:** `eval/`, `docs/reports/`, `docs/research/`, `docs/business/`, `paper/`, `business/`, `docs/LIMITATIONS.md`
- **History:** `PLAN.md`, `docs/day01_conclusion.md` … `docs/day12_conclusion.md`, `docs/PROJECT_CONCLUSION_DETAILED.md`, `CHANGELOG.md`

---

## Final conclusion — how to use Ops in all aspects

### 1. The short verdict

Ops is **complete and locally verified through Phase 12** for its supported scope: one local gateway, one adaptive routing/control layer, a complete 20-route React UI at `/next/`, a default-on fail-closed `bubblewrap` OS sandbox for untrusted verification, hardened SSRF-safe Data Hub APIs & validator, rollback previews with `DiffViewer` and explicit `confirm: true` protection, a CLI, SDK/contracts, browser/accessibility/Playwright smoke suites, and a clean, checksum-verified Linux source archive. It runs with **no API keys** through the mock provider, and accepts real provider keys server-side when you are ready.

Readiness verdict:
- **Local beta:** **READY**
- **Controlled staging:** **CONDITIONAL** (requires live provider validation, remote CI verification, and staging soak testing)
- **Public production:** **NOT READY** (live-provider validation, 12 stale provider-limit records, socket-level IP pinning, `gitleaks`/`semgrep`, independent pentest, remote CI `bwrap` runner compatibility, PostgreSQL runtime, production load/soak tests, and signed native desktop installers remain open)

The synthetic benchmark deliberately does **not** claim a win over the best single model; Ops' value is auditable, explainable, local control.

### 2. Fastest path: open and finish first-run setup

From `/home/cherry/Ops/ops` (after `bash scripts/setup.sh` once):

```bash
npm run open
```

That builds the React app, starts the managed mock gateway on `127.0.0.1:8787` if needed, verifies the app responds, and opens **http://127.0.0.1:8787/next/onboarding** when a desktop display is available (otherwise the URL is printed).

1. On **Onboarding**, enter an email and a password of **at least 10 characters**, then choose **Create owner account**.
2. This creates the workspace owner, signs you in with an HttpOnly session cookie + CSRF token, and lands on Account management.
3. Use the left navigation (desktop) or the menu button (mobile) to move through the app. On mobile, the same navigation opens in a clean drawer; theme and appearance live in **Settings**.
4. Optional: verify the email from **Onboarding → Send verification token → Confirm**, invite members with a temporary password and role, and review **Recent audit events**.
5. Optional: if you forget the password, use **Forgot password?** to request a reset, then run `.venv/bin/ops auth reset --email you@example.com` locally to issue a token through the documented local recovery path.

Expected result: you are signed in, `/next/` shows **Home** with a live session/gateway summary, and every page below is usable. If the gateway is not running, start it with `.venv/bin/ops start --mock`; check it with `.venv/bin/ops status` and `.venv/bin/ops logs --lines 50`.

### 3. What each page is for (inputs → what to expect)

| Page | What you provide | What happens / what to expect |
|---|---|---|
| **Home** (`/`) | Nothing (read-only dashboard) | Live workspace/session summary, projects/tasks/approvals/quota/provider/optimizer/agent activity stats, recent projects, platform status, link to Security overview, and quick links. |
| **Coding Workspace** (`/workspace`) | Project root (defaults to selected project), file path, editor content, search text, terminal command, Git message/URL/branch | Embedded Monaco workspace keyed by selected project: guarded file tree/search/edit/save/rollback, allow-listed terminal, Git status/diff/stage/commit/clone/branch, approval-gated destructive Git. |
| **Agents** (`/agents`) | Read-only overview | Agent roster (Orchestrator/Researcher/Planner/Workspace) with dashboard-backed task/approval/event counts and activity list; actual runs happen on Tasks/Workspace/Planner with approvals. |
| **Providers** (`/providers`) | Admin/owner `Check config` or `Probe models` | Provider cards with capability/key-presence badges; config checks and live model-list probes use existing endpoints and never send chat completions; non-admin users see restriction notes. |
| **Benchmarks** (`/benchmarks`) | Read-only overview | Aggregated measured Router Lab comparisons: model summary (runs/ok/blocked/failed, avg latency, tokens, cost) and recent comparisons; empty state points to Model Optimizer. |
| **Research** (`/research`) | Query + documentation URL | Runs `/v1/ops/research` with validation and allow-list/robots/injection safety boundary; displays sanitized snippets, blocked URLs, removed-line count, and summary. |
| **Security** (`/security`) | Read-only overview (admin-only members/audit) | Session/account summary, privacy & spend controls from settings/dashboard, workspace member directory and audit log for admins/owners, hardening notes. |
| **Onboarding** | Email + password (≥10 chars); optional verification token, member email/temp password/role | First-run owner creation or sign-in; account details, email verification, member invites/role changes, workspace-scoped audit events, account deletion. Password recovery links to the local CLI reset path. |
| **Tasks** (`/tasks`; legacy `/mission` redirects) | Task description, project root (default `.`), **Verify after edits** | Starts a coding mission: plans bounded steps, requests approval for high-risk changes, records checkpoints/events/approvals, verifies edits when checked, and resumes/rolls back from a session. **Task board** lists persisted tasks; load one to run or inspect. |
| **Projects** (`/projects`) | Project name, root under workspace, description; or repository URL/optional branch/target folder | Creates a project folder when needed or imports a repository; lists active/archived projects; shows per-project tasks, memory, workflows, files-preserved flag, and audit activity. Archive/restore or remove the project record; **workspace files are never deleted** by project removal. |
| **Workflows** (`/workflows`) | Workflow title/goal/project root; task title/stage/priority/estimate; citations (claim/fact or assumption/source URL/excerpt); approval gates; blockers | Persists SDLC workflow boards with tasks, citations, gates, and **planning-only** release readiness. Nothing is deployed, published, tagged, or pushed by the readiness check. |
| **Sessions** (`/sessions`; legacy `/session` redirects) | Session id (optional), project root, file paths, search text, terminal command, Git commit message, repo URL/branch | Local Monaco scratchpad; tasks/checkpoints for a session; guarded workspace file tree/search/editor/diagnostics; allow-listed terminal command execution; Git status/diff/stage/commit; clone/branch import; approval-gated destructive Git; history and rollback. |
| **Memory** (`/memory`) | Project root; content/tags/kind/trust; index query; optional embedding provider | Add/list/search/delete per-user, per-workspace, per-project memory; untrusted text stays labelled and cannot become policy. Builds an ignore-aware scoped index and returns matching chunks with provenance/trust labels. Provider embeddings require credentials; deterministic/local fallback stays labelled. |
| **Usage & Quotas** (`/usage`; legacy `/quota` redirects) | Nothing (refresh / open Model Optimizer) | Tracked provider quota rows, available count, earliest reset, daily paid-cap remaining, provider load with reset windows, estimates labelled as estimates and rules from `limits.yaml`. |
| **Models** (`/models`) | Provider key value (admin/owner, paste and save/replace/remove) | Lists configured providers and local model catalogue with declared capability badges. Keys are stored server-side only and never returned to the browser. Use `.venv/bin/ops keys list` to see presence (`MISSING`/present), never values. |
| **Model Optimizer** (`/optimizer`; legacy `/router` redirects) | Task text, optional comma-separated models, max tokens; routing task/policy/preferred model/execution mode; evaluation task type/models | Runs a measured side-by-side comparison against up to 4 enabled models (tiny token budget); explains routes (dry run) or executes a routed request through the provider with retry/fallback details, routing history, and cost/latency estimates; runs mock benchmark evaluations and shows persisted evaluation history/per-case results. Disabled/paid/local-only/open-circuit candidates are reported as blocked without network calls; evaluation is mock-only (live rejected). |
| **Planner** (`/planner`) | Task, deadline, project root, optional **Private work** | Produces an ETA p50/p90 band, per-step schedule, risks, at-risk options, and exact paid-approval boundary. All durations are local estimates and private work forces local/no-training models. |
| **Activity** (`/activity`; legacy `/insights` redirects) | Analytics window (days), refresh | Local analytics totals (requests/switches/verified attempts/models), clearly labelled savings estimates vs actual cost, ETA accuracy, quota utilisation, and daily history. Telemetry export preview requires explicit server opt-in. |
| **Extensions** (`/extensions`) | Nothing; copy connection JSON/snippets | Connection details (`base URL`, `model: auto`, placeholder key) and copyable client setup for OpenAI-compatible agents. Lists shipped extensions honestly and marks MCP/skills/hooks/plugins as planned until their runtime exists. |
| **Settings** (`/settings`) | Theme/accent/density/motion choices; server gate mode, daily paid cap, private patterns, telemetry opt-in; export | Appearance changes persist locally and apply immediately. Server settings save with CSRF and are enforced by the gateway. Account data export downloads a JSON snapshot (secret-redacting, workspace-scoped) and never includes passwords, tokens, or provider keys. |
| **Command palette** | `Ctrl K` (`⌘ K` on macOS) then type | Searches routes and actions (navigate, cycle themes/accents, density/motion, copy URL). Notifications/alerts show recent toast history and can be dismissed or cleared. |
| **Sign out** | Account menu → Sign out | Clears the browser session, returns to sign-in, and leaves local account state intact. |

### 4. Recommended end-to-end operating sequence

1. **Setup once:** `bash scripts/setup.sh` (creates `.venv`, installs Python/npm dependencies, copies `*.example` configs if missing).
2. **Launch:** `npm run open` (offline mock provider) or configure real providers first (see below).
3. **Account:** create the owner on `/next/onboarding`; use a password ≥ 10 characters.
4. **Configure:** open **Models** to review providers/models; save keys only if going live. Open **Settings** to choose theme/accent/density/motion and set cost gate / daily cap / private patterns.
5. **Create or import a project:** **Projects → New project** (folder under workspace) or **Import repository** (https/file URL). Then select it to see overview and settings.
6. **Work:** use **Tasks** for a coding task, **Coding Workspace** for files/search/terminal/Git, **Agents** to review activity, **Providers** to check configuration, **Research** for sanitized docs, **Benchmarks** for measured comparisons, **Planner** before a deadline, **Model Optimizer** for comparisons, and **Memory** to save/search project facts.
7. **Govern:** record workflow tasks, citations, and approval gates on **Workflows**; review spend/quota on **Usage & Quotas** and **Activity**; review controls/audit on **Security**; approve or reject high-risk actions where prompted.
8. **Verify:** inspect results in **Mission → Run control/Plan/Checkpoints/Events**, `ops explain --last`, and the verifier output. Save/rollback workspace edits from **Session → History & rollback**.
9. **Back up / recover:** `.venv/bin/ops db backup`, `.venv/bin/ops db integrity-check`, `.venv/bin/ops db restore <backup>`; reset a local password with `.venv/bin/ops auth reset --email <email>`.
10. **Stop:** `.venv/bin/ops stop` (managed gateway). Runtime state stays under `.ops/`.

### 5. Using real providers (when you have credentials)

```bash
cp ops.yaml.example ops.yaml                      # edit providers.<name> if needed
.venv/bin/ops keys set groq --from-env GROQ_API_KEY
.venv/bin/ops keys list                           # confirms presence only, never values
.venv/bin/ops models refresh
.venv/bin/ops serve --config ops.yaml             # or: ops start --config ops.yaml
```

Also supported: `ops keys remove <provider>`, `ops models probe`, `ops smoke`, and saving/removing keys from **Models** as an owner/admin. Keys live in the OS keyring when available, otherwise an encrypted fallback unlocked by `OPS_KEYSTORE_PASSWORD`; they are never written to SQLite, logs, or browser storage.

### 6. What to use where

- **React app `/next/`** is the primary complete day-to-day UI. It covers auth/onboarding, task missions, projects, workflows, workspace/files/Git, memory/index, quota, models/keys, router lab, planner, insights, extensions, settings/export, mobile drawer, command palette, and accessibility.
- **CLI `.venv/bin/ops`** is the automation/operations surface: service lifecycle, config/keys, DB backup/migrate, tasks/agents/checkpoints, memory/index, plan/forecast/private, verify/explain/report/gate, hub/quota, eval, purge, completion.
- **API** is the integration surface: OpenAI-compatible `/v1/chat/completions` and `/v1/models`; product API `/v1/ops/*`; typed `/api/v1/*` reads and bounded idempotent run/approval mutations; health at `/healthz`. Base URL `http://127.0.0.1:8787/v1`, model `auto`, API key any non-empty local placeholder.
- **Classic Studio `/app/`** remains directly reachable as a backward-compatible static fallback; React pages no longer link to it or depend on it.
- **VS Code extension / Tauri shell** are included as source/extension package; treat desktop native installers as unverified on this host unless you build them on a prepared machine.

### 7. Inputs, expectations, and verification

- **Inputs:** browser UI forms listed above, CLI flags (see `ops <command> --help`), OpenAI-compatible requests, or local config files (`ops.yaml`, `limits.yaml`, `provider_training.yaml`, `.env`). Files/terminal output are treated as untrusted data; private patterns and trust labels stay enforced server-side.
- **Expected outputs:** immediate in-page status/toast or structured error panels; persisted state in SQLite under `.ops/`; explain records for routing; checkpoints/approvals for agent runs; verifier results; exportable JSON account snapshot; source package + checksum. Nothing is fabricated when a dependency/credential is absent — missing keys are reported `MISSING`, estimates are labelled estimates, and unsupported surfaces are marked planned/unavailable.
- **Local verification commands:**

```bash
# Frontend + accessibility + browser smoke
npm run typecheck && npm run lint
npm --prefix apps/web run test -- --run   # 59 tests / 12 files
npm run build:web
npm run test:a11y                          # 82 authenticated combos, 0 violations/overflow
npm run test:e2e                           # CDP smoke, 12 steps
PLAYWRIGHT_EXECUTABLE_PATH=/usr/bin/google-chrome npm run test:e2e:playwright

# Python + coverage + static checks
.venv/bin/pytest -o addopts="" -q --cov=src/ops --cov-fail-under=80 -W error::ResourceWarning
.venv/bin/ruff check . && .venv/bin/ruff format --check . && .venv/bin/mypy src/ops

# Studio, VS Code, docs, acceptance, package
node --test web/studio/tests/*.test.js
npm --prefix extensions/vscode test
.venv/bin/python scripts/build_docs_site.py
.venv/bin/python scripts/live_auth_acceptance.py
.venv/bin/python scripts/live_lifecycle_acceptance.py
OPS_PACKAGE_MODE=source bash scripts/package_linux.sh && (cd dist && sha256sum -c SHA256SUMS)
```

Expected latest local results are recorded in section **Current verified snapshot** above: Python **526 passed, 1 skipped** at **84.55%** coverage (host kernel, live `bwrap`), ruff/format (**504 files**), mypy (**161 files**), web **69 passed / 13 files**, web typecheck/lint/build pass, a11y **82/0**, CDP **12/12**, Playwright `smoke` + `mission_history` pass, Alembic head `0003_optimizer_evaluations`, Studio **31**, VS Code **6**, docs **34 pages**, live auth **15/15**, live lifecycle **25/25**, manual smoke **9/9 PASS**, `pip-audit` **0**, `npm audit` **0**, Bandit **0 high**, secret scan **0 hits / 905 files**, seed audit **0 errors / 31 warnings**, and `dist/ops-0.1.0.dev1-linux-x86_64.tar.gz` (`SHA256SUMS` `OK`). No commit, tag, push, publish, or deploy is implied or performed.

### 8. Data, safety, and cleanup rules

- `.ops/` is live local state (SQLite databases, logs, uploads, memory, checkpoints, backups, pid). Back it up with `ops db backup`; never commit it. Use isolated temp state for destructive drills.
- Safe cleanup: remove disposable gateway state/temp screenshots in `/tmp` and regenerable caches (`.pytest_cache`, `.mypy_cache`, `.ruff_cache`, `__pycache__`, `.coverage`, `build/linux` staging) — never delete `.ops/*.db`, user uploads, memory, backups, gate reports, or historical evidence without explicit approval.
- To reset only accounts/sessions/provider keys, stop the gateway and run `.venv/bin/ops purge --auth --yes`; to remove a single key use `.venv/bin/ops keys remove <provider>`.

### 9. Final conclusion

Ops delivers a **complete, explainable, secure, local-first control plane** for AI coding agents, verified through Phase 12:
- **Core platform:** local OpenAI-compatible gateway, adaptive quota/deadline-aware routing with persisted explanations, 20-route React UI at `/next/`, classic Studio fallback at `/app/`, CLI (`ops`), Python/TS SDK & contracts, VS Code extension (`.vsix`), and reproducible Linux source archive (`dist/ops-0.1.0.dev1-linux-x86_64.tar.gz`).
- **Safety & reliability:** default-on fail-closed `bubblewrap` OS sandbox (`Verifier.run`), hook-disabled `GitWorkspace`, explicit rollback preview/`DiffViewer` with `confirm: true`, hardened SSRF-safe `HttpFetcher`, XML `<!DOCTYPE`/`<!ENTITY` rejection + 5 MB cap, bounded `MemoryRateLimiter`, atomic `0o600` `SecretStore` writes, and verified SQLite backup/integrity/restore.
- **Honesty:** mock evaluations, estimates, and stale seed records (0 errors, 31 warnings) are explicitly labelled; no provider quotas, scores, or live-provider results are fabricated.

Run the entire application now with:

```bash
# First time only (creates .venv, installs deps, seeds local *.yaml configs)
bash scripts/setup.sh

# Launch everything (builds React app, starts managed mock gateway, opens /next/onboarding)
npm run open
```

Verify changes with the commands above, add real provider credentials when available, and treat the listed external blockers as the honest boundary of what has been proven here. **Local beta: READY · Controlled staging: CONDITIONAL · Public production: NOT READY.**

---

## Contributing, license, and citation

- Contribution guidelines: `CONTRIBUTING.md`; behavior expectations: `CODE_OF_CONDUCT.md`.
- License: see `LICENSE`. Third-party notices: `THIRD_PARTY_NOTICES.md`.
- Citation metadata: `CITATION.cff`.
- No commit, tag, push, publish, deploy, or public posting is performed without explicit owner approval.
