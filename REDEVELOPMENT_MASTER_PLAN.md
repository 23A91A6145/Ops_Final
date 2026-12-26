# OPS Redevelopment Master Plan

- **Date:** 2026-12-21
- **Repository:** `/home/cherry/Ops/ops` (branch `master`, no commits yet; existing staged/untracked work preserved)
- **Authority:** Master redevelopment and completion directive
- **Status vocabulary:** `NOT STARTED` / `IN PROGRESS` / `IMPLEMENTED` / `VERIFIED LOCALLY` / `ACCEPTED` / `BLOCKED` / `NOT SUPPORTED`

## 1. Guardrails

- Work in the existing repository; preserve all user work, Git history, data, configs, uploads, and docs.
- Do not run `git reset --hard`, `git clean`, mass deletion, DB recreation, or migration downgrade. No commit, tag, push, publish, deploy, or paid-provider call without explicit approval.
- Do not add fake UI actions or claim unverified behavior. Use mock/local providers in tests; real-provider keys and external validation remain user-supplied / blocked.
- Ask only for genuine business, credential, destructive, or deployment decisions.
- Phase 0 backup before any changes: `/home/cherry/ops-backups/ops-phase0-20261221T043648Z.tar.gz` (`sha256 eedd9b9d90215d332c6b99ea835051e094541151297c501f3beecc47d429ed72`), containing `.ops/` user data.

## 2. Verified baseline (2026-12-21 Phase 0)

| Check | Result |
|---|---|
| `.venv/bin/python` / Node / Chrome | Python 3.14.4, Node v24.18.0, `/usr/bin/google-chrome` |
| `npm run typecheck` | PASS |
| `npm run lint` | PASS |
| `npm --prefix apps/web run test -- --run` | PASS (45 tests / 11 files) |
| `npm run build:web` | PASS |
| `.venv/bin/ops doctor` | Healthy; 6 stale `limits.yaml` warnings (`verified_on` 21 days old for openrouter/groq/gemini/nvidia/huggingface/cerebras) |
| `pytest tests/unit/test_startup_lifecycle.py tests/unit/test_config.py` | PASS |
| Live topology | Gateway pid 19988 on `127.0.0.1:8787` (`ops start --mock`); Vite pid 33146 on `127.0.0.1:5173`; `/next/` proxy OK |
| Config | `ops.yaml`, `limits.yaml`, `provider_training.yaml` absent at audit; gitignored examples exist; local copies now seeded by `scripts/ensure-local-config.sh` |

## 3. Phase plan and status

| Phase | Scope | Status | Evidence / next action |
|---|---|---|---|
| **0 — Audit & safety baseline** | Inventory repo/runtime/config/data; back up `.ops`; verify baseline checks | **VERIFIED LOCALLY** | This document §2; backup above; no destructive actions taken |
| **1 — Startup & integration reliability** | Local config seeding, one-command dev/open health flow, health probe, clear port/gateway failures, proxy diagnostics | **VERIFIED LOCALLY** | `scripts/ensure-local-config.sh`, `dev.sh`, `dev-web.sh`, `health.sh`, `open.sh`; `package.json` `health`/`dev:web`; Vite error handler in `apps/web/vite.config.ts`; tests in `test_startup_lifecycle.py`; see `FINAL_ACCEPTANCE_REPORT.md` |
| **2 — Product architecture & UI** | Target navigation/product shell consolidation and missing product surfaces | **VERIFIED LOCALLY** | Consolidated React `/next/` shell with Workspace / AI Intelligence / Operations / Utilities groups and 20 routes; new service-backed pages Workspace, Agents, Providers, Benchmarks, Research, Security; legacy aliases; home dashboard on real data; classic `/app` retained. Evidence: web 52 tests/12 files, typecheck/lint/build, a11y 82 combinations 0 violations/overflow, Playwright system-Chrome smoke 1 passed |
| **3 — Coding workspace** | Project-scoped file tree, guarded edit, search, terminal, git stage/commit/clone/branch, conflict-checked rollback; optimistic save/delete conflicts, required digest-checked delete, UTF-8 text upload, byte download, repository metadata/secret path blocking | **IMPLEMENTED / VERIFIED LOCALLY (existing + hardening)** | `gateway/workspace_routes.py`, `agents/workspace*.py`, workspace tests; allow-listed and rooted, **NOT** an OS sandbox. Binary upload remains download-only; fuller editor/diff UX remains partial |
| **4 — Provider registry** | Generic OpenAI-compatible adapters, mock provider, capability flags, URL/SSRF checks, key storage | **IN PROGRESS** | 8 configurable `kind: openai` providers (ollama, openrouter, groq, gemini, nvidia, huggingface, cerebras, zen) + mock; shared OpenAI-compatible adapter; live adapters/smoke **BLOCKED** on credentials; see `PROVIDER_SUPPORT_MATRIX.md` |
| **5 — Model optimizer / quota routing** | Task classification, policy filtering, scoring, priors, Thompson bandit, predictor, cascade/lab, explain records | **IMPLEMENTED / VERIFIED LOCALLY (existing)** | `src/ops/router/*`, router/unit/acceptance tests; synthetic/replay only; no claim of beating best single model; see `MODEL_ROUTING_DESIGN.md` |
| **6 — Agents** | Planner, executor, reviewer, orchestrator, approvals, checkpoints/resume/cancel, monitor | **IMPLEMENTED / VERIFIED LOCALLY (existing)** | `src/ops/agents/*`, lifecycle acceptance (25/25); high-risk diff UX partial; no sandbox |
| **7 — Research & data** | Data hub/collector, research endpoint, benchmarks, priors | **IN PROGRESS** | `/v1/ops/research`, `data_hub` schema/store, classifier/priors exist; dedicated React Research and Benchmarks pages implemented and locally tested; live data collection/external datasets/real benchmark outcomes unverified |
| **8 — Workflows & security** | Project/file workflows, release gates, auth/session/CSRF, rate limits, key handling, remote-bind gate | **IMPLEMENTED / VERIFIED LOCALLY (existing)** | `workflow_routes.py`, `auth/service.py`, `gateway/security.py`, `rate_limit.py`, local auth/lifecycle acceptance; external pentest/MFA/OAuth/RLS **NOT SUPPORTED / BLOCKED**; see `SECURITY_REVIEW.md` |
| **9 — Performance & scale** | Benchmarks, load/latency budgets, resource guardrails | **NOT STARTED** | Existing bounded limits/timeouts and router lab are local only; no production load/soak evidence |
| **10 — Distribution** | Packaging, docs site, extension, desktop shell | **IN PROGRESS** | Linux source package `dist/ops-0.1.0.dev1-linux-x86_64.tar.gz` + `SHA256SUMS` verified previously; docs site 34 pages; VS Code extension 6 tests; Tauri desktop **BLOCKED** by host GTK/WebKit/cairo; macOS/Windows/signing/publish **NOT STARTED / BLOCKED** |
| **11 — Final acceptance** | Verification report, honest limits, operating guide | **IN PROGRESS** | Phase 0–1 evidence appended to `FINAL_ACCEPTANCE_REPORT.md`; later phases remain listed above with honest blockers |

## 4. Immediate next sequence

1. Re-run the full local verification battery after Phase 1 changes and record exact output in `TESTING_AND_QUALITY_REPORT.md`.
2. Phase 2 completed locally (2026-12-21): alternative service-backed routes/pages, consolidated navigation, tests, a11y, and smoke recorded in `TESTING_AND_QUALITY_REPORT.md` and `docs/daily_log.md`.
3. Remaining work is primarily Phase 4/9/10 hardening and external validation; Phase 3 workspace hardening is complete locally: OS sandbox, live provider credentials/calibration, production load/soak, independent security review, PostgreSQL runtime, packaging/deploy approvals.
4. Keep `IMPLEMENTATION_STATUS.md` updated per phase; never mark a phase `ACCEPTED` without local command evidence and explicit external blockers listed.
