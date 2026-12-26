# PLAN.md — execution tracker

Status key: `[x]` generated/verified locally, `[ ]` pending or requires user action.

## Day 1 — Foundation

- [x] T-1.0 Inputs and scope: `inputs/day01_inputs.md`
- [x] T-1.1 Research sprint: `docs/research/`
- [x] T-1.2 PRD: `PRD.md`
- [x] T-1.3 SPEC and AGENTS: `SPEC.md`, `AGENTS.md`
- [x] T-1.4 Repo, CI, skeleton: `pyproject.toml`, `.github/workflows/ci.yml`, `src/ops/`, `tests/`
- [ ] T-1.5 OpenCode plus free-model test: `docs/stall_log.md` prepared; live two-model test requires user keys
- [x] T-1.6 Data Hub: `data_hub/schema.sql`, `data_hub/README.md`
- [x] T-1.7 Business: `docs/business/`
- [x] T-1.8 ADRs: `DECISIONS.md`
- [x] Ritual: `PLAN.md`, `MEMORY.md`, `docs/daily_log.md`, `docs/day01_conclusion.md`, `inputs/day02_inputs.md`

## Day 1 checks

- [x] `pytest -q` run and result recorded in `docs/daily_log.md`
- [x] `ruff check .` run and result recorded
- [x] `ruff format --check .` run and result recorded
- [x] `mypy src/ops` run and result recorded
- [x] Secret scan config present; no keys in repo
- [ ] Two different free models each complete one tested change
- [ ] Outside-user free-tier task >=1

## Day 2 handoff

- [x] `inputs/day02_inputs.md` created
- [ ] User confirms provider readiness
- [ ] User supplies local Ollama model name
- [ ] User confirms MIT licence or override

## Day 2 — PART_02 gateway and adapters

- [x] T-2.1 Config, secrets, provider protocol
- [x] T-2.2 Mock provider with simulated reality
- [x] T-2.3 FastAPI gateway with OpenAI errors, SSE, tools, request ids, redacted logs
- [x] T-2.4 Real adapter configuration for Ollama, Zen, Groq, Gemini, OpenRouter, NVIDIA, HF, Cerebras
- [x] T-2.5 SQLite model catalogue and `ops models refresh/list`
- [ ] T-2.6 OpenCode live task through `ops/auto`; blocked on keys/models
- [x] T-2.7 Basic fallback with `x-ops-model` and `x-ops-reason`
- [x] Ritual: `docs/research/part02_*.md`, `docs/day02_conclusion.md`, `docs/guides/`, updated log/inputs

## Day 2 checks

- [x] `pytest -q`: 28 passed.
- [x] `ruff check .`: All checks passed.
- [x] `ruff format --check .`: all files formatted.
- [x] `mypy src/ops`: Success, no issues in 53 source files.
- [x] `pre-commit run --all-files`: all configured hooks passed.
- [x] Forced 429 on mock provider A answered by provider B with no client error.
- [x] No secret appears in stderr log test.
- [ ] `ops serve --mock` manually exercised with curl and OpenCode.
- [ ] OpenCode completes one real task with at least two real providers behind it.

## Day 3 — PART_03 quota engine and Data Hub

- [x] T-3.1 YAML limits registry with provenance, reset rules, expiry, concurrency, and stale warnings.
- [x] T-3.2 Persistent quota tracker with injectable clock, token buckets, daily counters, rolling windows, and `Retry-After` blocking.
- [x] T-3.3 Five offline Data Hub ingesters: catalog, limits, price, bench, news.
- [x] T-3.4 Gated priors builder with credibility, recency decay, quality weighting, and YAML output.
- [x] T-3.5 `ops hub show <model>` and `ops hub stale` provenance viewers.
- [x] T-3.6 Disabled-by-default collector schedule with jitter and run reports.
- [ ] T-3.7 Live dogfooding session; skipped by user choice for offline/mock-only work.
- [x] Router classifier, tie-only prior scoring, and explain records for every decision.
- [x] Ritual: `docs/research/part03_*.md`, `inputs/day03_inputs.md`, `docs/guides/data_hub.md`, `docs/day03_conclusion.md`, updated log/memory/README.

## Day 3 checks

- [x] `pytest -q`: 55 passed.
- [x] `ruff check .`: All checks passed.
- [x] `ruff format --check .`: all files formatted.
- [x] `mypy src/ops`: Success, no issues in 69 source files.
- [x] `pre-commit run --all-files`: all configured hooks passed.
- [x] All five ingesters pass on fixtures; no live collection was performed.
- [x] Quota state survives restart and blocks until `Retry-After` in offline tests.
- [ ] Live catalogue, limits, bench, and news collection; blocked by offline-only choice.
- [ ] OpenCode dogfooding; blocked by no live gateway session.

## Day 4 — PART_04 inputs, extraction, variables, project understanding

- [x] T-4.1 Project profiles for Python, JS, Go, and Rust with `ops.project.yaml`.
- [x] T-4.2 Variable and secret manager with clear precedence, masking, and `.env` import dry runs.
- [x] T-4.3 JSON base64 upload API with bounds, allow-list, safe ZIP/TAR extraction, and manifests.
- [x] T-4.4 Native text, CSV, JSON, YAML, code, DOCX OOXML, degraded PDF, and image-skip extraction.
- [x] T-4.5 SQLite FTS5 index with safe symbols, optional hash embeddings, and incremental updates.
- [x] T-4.6 Token-diet context builder, debug endpoint, and ten recorded tasks.
- [x] T-4.7 Task intake API, SQLite persistence, and `ops task submit/status`.
- [x] T-4.8 Safety review pass: hostile archives, private paths, secret masking, untrusted evidence blocks.
- [x] Ritual: `docs/research/part04_*.md`, `inputs/day04_inputs.md`, `docs/day04_conclusion.md`, updated log/memory/README/guides.

## Day 4 checks

- [x] `pytest -q`: 88 passed.
- [x] `ruff check .`: All checks passed.
- [x] `ruff format --check .`: all files formatted.
- [x] `mypy src/ops`: Success, no issues in 81 source files.
- [x] `pre-commit run --all-files`: all configured hooks passed with the activated virtual environment.
- [x] Hostile archive tests pass: zip-slip, symlink, bomb, nested archive, and size limits.
- [x] `ops init` works on Python, JS, and docs-heavy fixtures.
- [x] Upload → extract → index → retrieve returns relevant evidence.
- [x] Token savings on ten recorded tasks: 68.2%–81.8%, target >=40%.
- [x] No secret printed by `ops vars list` or other PART_04 commands.

## Day 5 — PART_05 router, classifier, cascade, verifier

- [x] T-5.1 Hard-constraint filter with reasons for every dropped candidate.
- [x] T-5.2 Rule plus hash-prototype classifier with 20-prompt accuracy report.
- [x] T-5.3 Weighted scoring with expiry urgency, quota pressure, and per-term explanations.
- [x] T-5.4 Seeded Thompson bandit, optional calibrated success predictor, and persistence.
- [x] T-5.5 Sandboxed verifier runner and pytest/jest/ruff/eslint/tsc parsers.
- [x] T-5.6 L0–L3 cascade with L0-first step types and escalation reasons.
- [x] T-5.7 Decision JSONL, plain-language explanations, `ops explain`, and decisions API.
- [x] T-5.8 Router decisions, verification payload, and verifier API wired into the gateway.
- [x] Ritual: `docs/research/part05_*.md`, `inputs/day05_inputs.md`, `docs/day05_conclusion.md`, router notebook, updated log/memory/README/guides.

## Day 5 checks

- [x] `pytest -q`: 113 passed.
- [x] `ruff check .`: All checks passed.
- [x] `ruff format --check .`: all files formatted.
- [x] `mypy src/ops`: Success, no issues in 86 source files.
- [x] `pre-commit run --all-files`: all configured hooks passed with the activated virtual environment.
- [x] Router eval seed 7, 900 tasks: bandit tasks-per-quota 0.7989 beats fixed-order 0.6022 and round-robin 0.5944.
- [x] Classifier accuracy: 20/20 on `tests/fixtures/part05_labelled_prompts.json`.
- [x] Verifier tests cover pass, fail, timeout, missing tool, shell/path escape, and output cap.
- [ ] OpenCode `ops/auto` multi-model step validation; blocked by offline/mock-only scope.

## Day 6 — PART_06 agents, checkpoint, and handoff

- [x] T-6.1 Agent framework: permissions, budgets, cancellation, event bus, orchestrator state machine.
- [x] T-6.2 Planner with validated JSON and deterministic heuristic fallback.
- [x] T-6.3 Reviewer with static rules, cross-provider review, and high-severity blocking.
- [x] T-6.4 Researcher with domain allow-list, robots policy, rate limit, cache, and untrusted-text stripping.
- [x] T-6.5 Memory agent and atomic `PLAN/MEMORY/DECISIONS/QUOTA` files with redaction.
- [x] T-6.6 SQLite + patch checkpointing and `ops agent resume` / `ops checkpoint` commands.
- [x] T-6.7 Context compaction with task, pins, recent turns, decisions, failures, and next action.
- [x] T-6.8 OpenAI/Gemini/text-JSON tool normalisation on ten fixtures.
- [x] T-6.9 Forced-limit-resume demo and recorded mock result.
- [x] Ritual: `docs/day06_conclusion.md`, `eval/notebooks/part06_handoff.md`, `inputs/day07_inputs.md`, updated log/memory/README/guides.

## Day 6 checks

- [x] `pytest -q`: 143 passed.
- [x] `ruff check .`: All checks passed.
- [x] `ruff format --check .`: all 189 files formatted.
- [x] `mypy src/ops`: Success, no issues in 96 source files.
- [x] `pre-commit run --all-files`: ruff, format, mypy, and pytest hooks passed.
- [x] Tool round trip: 9 valid fixtures preserve calls/results; 1 malformed fixture rejected.
- [x] Compaction: 348 to 208 tokens, 40.2% reduction, 69 messages dropped.
- [x] Forced-limit demo: provider A fails 3 times, provider B completes 3 calls, 4 checkpoints, verification passes.
- [ ] Live kill/restart of a running gateway; resume is covered at the store/orchestrator boundary only.
- [ ] Live free-tier 429 through real providers; blocked by offline/mock-only scope.

## Day 7 — PART_07 deadline planner, forecast, gates, and savings

- [x] T-7.1 Step estimation with heuristics, history medians, shrinking safety multiplier, and p50/p90.
- [x] T-7.2 Appendix A.4 scheduler with wait-for-reset, min finish/risk/cost choice, ETA, confidence, risks, options, and re-planning.
- [x] T-7.3 Exhaustion forecast with EWMA, time-to-exhaustion, probability before reset, cold-start flag, and backtest report.
- [x] T-7.4 Calibration analysis with Brier score, ECE, Platt before/after, reliability CSV/PNG/JSON.
- [x] T-7.5 Cost gate with `free_only`, `ask_before_paid`, `paid_allowed`, consent TTL, daily cap, and mid-run mode-change refusal.
- [x] T-7.6 Privacy filter with training policies, private paths, `ops/private`, and free-model banner.
- [x] T-7.7 Savings report with documented counterfactual, switch reasons, escalations, and estimated time saved.
- [x] T-7.8 Apps JSON contract in `SPEC.md` and `docs/api/plan.md`.
- [x] Ritual: `docs/day07_conclusion.md`, `eval/notebooks/part07_deadline.md`, `inputs/day08_inputs.md`, updated log/memory/README/guides.

## Day 7 checks

- [x] `pytest -q`: 184 passed; PART_07 subset 41 passed.
- [x] `ruff check .`: All checks passed.
- [x] `ruff format --check .`: all files formatted.
- [x] `mypy src/ops`: Success, no issues in 99 source files.
- [x] Three deadline scenarios produced p50/p90 ETA, confidence, and risks; impossible case returned four options.
- [x] Paid models are denied in `free_only`; cap and consent tests pass.
- [x] Private sessions drop remote `unknown` and `feedback` providers in tests.
- [ ] Live provider quota, real deadline, and real training-policy validation; blocked by offline/mock-only scope.
- [ ] Isotonic calibration; Platt scaling is implemented and isotonic is documented as deferred.

## Day 8 — PART_08 Studio, auth, onboarding, dashboard, and reports

- [x] T-8.1 Zero-build Studio shell, route navigation, API client, theme, skip link, and responsive layout.
- [x] T-8.2 Local accounts: PBKDF2, HttpOnly sessions, CSRF, lockout, first-run admin, and CLI password reset.
- [x] T-8.3 Onboarding for mode, preferred provider, optional Ollama model, agent client, and mock self-test.
- [x] T-8.4 Dashboard with current decision, quota bars, alerts, last 20 decisions, pause/resume, pin/unpin, force-switch, and approve-paid.
- [x] T-8.5 Task submission/list/detail API plus Studio task creation; uploads and agent runs remain API-driven.
- [x] T-8.6 Provider/key page with masked key state, set/replace/remove, enable/disable, and local configuration check.
- [x] T-8.7 Settings and reports for mode, cap, private patterns, theme, telemetry, savings, calibration, forecasts, and provenance.
- [x] T-8.8 SSE live snapshots with manual refresh fallback and visible estimate labels.
- [x] Ritual: `docs/day08_conclusion.md`, `inputs/day09_inputs.md`, `docs/guides/studio.md`, research docs, updated log/memory/README/guides.

## Day 8 checks

- [x] `pytest -q`: 193 passed; PART_08 auth/Studio subset 9 passed.
- [x] `ruff check .`: All checks passed.
- [x] `ruff format --check .`: all 221 files formatted.
- [x] `mypy src/ops`: Success, no issues in 102 source files.
- [x] `node --check` passes for Studio modules; `node --test` in `web/studio` passes 5 tests.
- [x] Auth, CSRF, lockout, onboarding, dashboard, settings, actions, reports, SSE, static serving, and auth-disabled access covered offline.
- [ ] Playwright onboarding-to-decision flow; no browser harness in the offline environment.
- [ ] Lighthouse accessibility >= 90 and desktop/mobile screenshots; unmeasured offline.
- [ ] Live provider run through the Studio; blocked by offline/mock-only scope.

## Day 9 — PART_09 managed service, desktop shell, VS Code extension

- [x] T-9.1 Managed gateway service with pid metadata, port checks, log rotation, health probe, graceful stop, and `ops start|stop|status|logs`.
- [x] T-9.2 CLI polish: start/stop/logs/version/update/completion/purge/eval, JSON flags, and a doctor with preview/bundle.
- [x] T-9.3 Tauri 2 shell source: main window, tray menu, deep links, single instance, autostart, notifications, CSP, fixed IPC, and sidecar script.
- [x] T-9.4 VS Code extension: status bar, commands, plan panel, SSE/polling, loopback validation, SecretStorage session, and `.vsix`.
- [x] T-9.5 Agent compatibility pack for OpenCode, Cline, Continue, and Aider with honest verification labels.
- [x] T-9.6 `ops update --check` with ETag cache and no silent downloads; `ops version --json`.
- [x] T-9.7 `ops doctor --preview|--bundle` with redaction and a 0600 zip.
- [x] Ritual: research notes, desktop/vscode/agent guides, `docs/day09_conclusion.md`, `inputs/day10_inputs.md`, updated log/memory/README.

## Day 9 checks

- [x] `pytest -q`: 213 passed.
- [x] `ruff check .`: All checks passed.
- [x] `ruff format --check .`: all 240 files formatted.
- [x] `mypy src/ops`: Success, no issues in 107 source files.
- [x] `cargo fmt --check` on the Tauri crate: clean.
- [x] Studio `node --check` and `node --test` pass (5 tests).
- [x] VS Code extension compile and gateway-client tests pass (6 tests); `.vsix` packaged.
- [x] Live mock service check: `start --mock --port 18879` -> healthy -> `status` -> `stop`.
- [x] Diagnostics bundle: preview and 7-file redacted zip written with 0600 permissions.
- [x] Status endpoint exposes mode, gate, paused, and pinned session state for editor/desktop clients.
- [ ] Full Tauri native build and Ubuntu Wayland tray/notification run; blocked by missing `glib-2.0.pc`/WebKitGTK packages in this container.
- [ ] VS Code webview/commands exercised in a running window; F5 or `@vscode/test-electron` remains.
- [ ] Live OpenCode/Cline/Continue/Aider task; clients other than OpenCode are not installed.
- [ ] Desktop and editor screenshots/recordings for the business track.

## Day 9 handoff

- [x] `inputs/day10_inputs.md` created with Android, tunnel, packaging, and release unknowns.
- [ ] User confirms an Android device/AVD and a private tunnel/VPN method.
- [ ] User supplies Windows/macOS test hosts or accepts EXPERIMENTAL labels.

## Day 10 — PART_10 packaging, PWA, cross-platform release

- [x] T-10.1 Linux archives: `scripts/package_linux.sh` (PyInstaller onedir or source), `install.sh`, `uninstall.sh`, `SHA256SUMS`, bundled-resource override.
- [x] T-10.2 Windows/macOS best-effort scripts (`package_windows.ps1`, `package_macos.sh`, PowerShell install/uninstall) with EXPERIMENTAL labels.
- [x] T-10.3 Studio PWA: manifest, icons, static-shell service worker, install metadata, mobile routes already present (status, plan, tasks, approvals, pause/resume).
- [x] T-10.4 APK wrapper cut per plan; Keystore/Play Store work deferred and documented.
- [x] T-10.5 Secure remote guide + enforced non-loopback password gate with Basic auth, `/healthz` exception, and failure limiter.
- [x] T-10.6 Release pipeline: tag-triggered matrix, artifact smoke tests, SBOM, pip-audit/npm audit, SHA256SUMS, GitHub Release.
- [x] T-10.7 `scripts/update_downloads.py` generates `web/site/downloads.json` with requirements and honest status labels.
- [x] T-10.8 `ops doctor --disk`, trace rotation (5 MiB × 3), and `ops purge --traces --older-than`.
- [x] Frozen-app path resolver for PyInstaller and venv installs; service relaunch uses the bundled entrypoint.
- [x] Ritual: `docs/day10_conclusion.md`, `docs/guides/remote.md`, `inputs/day11_inputs.md`, updated README/MEMORY/PLAN/log and CI package job.

## Day 10 checks

- [x] `pytest`: 229 passed.
- [x] `ruff check .`: All checks passed.
- [x] `ruff format --check .`: all 249 files formatted.
- [x] `mypy src/ops`: Success, no issues in 110 source files.
- [x] Studio `node --check` (including service worker) and helper tests pass (5).
- [x] Linux source archive built and `sha256sum -c SHA256SUMS` passes.
- [x] Source install into a temporary prefix; `ops --version` returns `0.1.0.dev1`.
- [x] Live source-install smoke: start --mock → `/healthz` → `/app/` → service worker → manifest → status → stop.
- [x] Remote gate smoke: `/healthz` 200; `/v1/ops/status` 401 without Basic auth, 200 with; `/app/` 401 without.
- [x] Non-loopback bind without password exits with a clear message.
- [x] Disk audit on installed copy: app 1.8 MiB, within the 200 MB target.
- [ ] Clean Ubuntu container/VM run (local check used a temporary prefix on the host).
- [ ] PyInstaller Linux archive build (not installed in this offline session; covered by release CI).
- [ ] Windows/macOS release-matrix smoke tests on real runners.
- [ ] Android PWA install over HTTPS on a device with the chosen tunnel.
- [ ] Native Tauri build and Wayland tray run; still blocked by missing `glib-2.0.pc`/WebKitGTK.

## Day 10 handoff

- [x] `inputs/day11_inputs.md` created with model pool, quota budgets, metric target, and unknowns.
- [ ] User supplies real model identifiers, account readiness, and paid-reference budget decision.
- [x] Pre-register `eval/PREREGISTRATION.md` before final Day 11 experiments; amended once to correct the task count.

## Day 11 — PART_11 evaluation, analytics, hardening

- [x] T-11.1 Frozen 30-task local suite with hidden tests, timeouts, difficulty, and SHA-256 verification.
- [x] T-11.2 Resumable outcome-matrix runner with hourly scheduling, mock/gateway modes, and raw JSONL.
- [x] T-11.3 Seeded replay simulator with eleven baselines/arms and configurable budgets/deadlines.
- [x] T-11.4 Dependency-free paired statistics, CSV/Markdown tables, and SVG figures.
- [ ] T-11.5 Live 10-20 task comparison; blocked by missing real model pool, accounts, keys, and paid budget.
- [x] T-11.6 Studio analytics aggregates plus opt-in, preview-first, redacted export.
- [x] T-11.7 Security hardening: SSRF URL validation, verifier traversal block, CSP/headers, body limit, auth/CSRF tests.
- [x] T-11.8 Chaos tests and in-process performance harness with recorded numbers.
- [x] T-11.9 `docs/LIMITATIONS.md` with synthetic-evidence and platform limits.
- [x] Ritual: `docs/day11_conclusion.md`, `docs/reports/part11.md`, `docs/reports/part11_performance.json`, updated README/MEMORY/PLAN/log.

## Day 11 checks

- [x] `pytest`: 254 passed.
- [x] `ruff check .`: All checks passed.
- [x] `ruff format --check .`: all 279 files formatted.
- [x] `mypy src/ops`: Success, no issues in 118 source files.
- [x] Suite verification: valid, 30 tasks, expected hash equals actual.
- [x] Synthetic matrix: 270 rows; replay: 44 budget/policy summaries; report regenerates from raw data.
- [x] Honest result recorded: synthetic no-win; Ops 0.700 vs best-single 0.900 at 25 requests/day, ties at 50/100/200.
- [x] Performance: routing p95 37.944 ms, startup 51.166 ms, peak RSS 107.41 MiB; all targets pass on this host.
- [ ] Real-provider matrix and live comparison.
- [ ] Optional public-benchmark subset.
- [ ] External penetration test and real-browser analytics/accessibility checks.

## Day 12 — PART_12 launch, docs site, paper, business package

- [x] T-12.1 Docs + download site: stdlib builder (`scripts/build_docs_site.py`), 32 pages, download page from `web/site/downloads.json`, GitHub Pages workflow (`.github/workflows/docs.yml`). Site enabled in repo settings is pending owner action.
- [ ] T-12.2 Trial run with 5 real users; blocked — no trial users, install times, or quotes available.
- [ ] T-12.3 Demo video; script written (`business/demo_script.md`), not recorded.
- [ ] T-12.4 Release v0.1.0; CHANGELOG/README/SECURITY/CONTRIBUTING/CODE_OF_CONDUCT/CITATION/THIRD_PARTY prepared. Tag/publish pending explicit owner approval and a clean-machine check.
- [x] T-12.5 Preprint draft (`paper/ops.md`) + submission checklist (`paper/README.md`); `[CITE]` markers must be verified before submission.
- [x] T-12.6 Pitch deck (10 slides) + one-pager (`business/pitch_deck.md`, `business/one_pager.md`).
- [x] T-12.7 Data room (`business/dataroom/`) with architecture, evaluation, metrics, team template, legal, dependencies.
- [x] T-12.8 Outreach list (20 targets, none contacted) + 30/60/90 plan (`business/outreach_list.md`, `business/plan_30_60_90.md`).
- [x] T-12.9 Retrospective (`docs/retro_day12.md`).
- [x] Ritual: `docs/day12_conclusion.md`, `docs/final_conclusion.md`, `inputs/day12_inputs.md`, updated README/MEMORY/PLAN/log/CHANGELOG.
- [x] Completion pass: `docs/ACTION_PLAN.md` (master what-to-do-now guide), `docs/guides/provider-onboarding.md`, `docs/RELEASE_CHECKLIST.md`, `docs/OPERATOR_RUNBOOK.md`, `docs/SUPPORT.md`, `docs/FAQ.md`, `docs/GLOSSARY.md`, `scripts/preflight.py` (+ tests), GitHub issue/PR templates, Dependabot, and expanded provider examples.

## Day 12 checks

- [x] `pytest`: 265 passed (includes 5 docs-site and 6 preflight tests).
- [x] `ruff check .`: All checks passed.
- [x] `ruff format --check .`: all 325 files formatted.
- [x] `mypy src/ops`: Success, no issues in 118 source files.
- [x] Docs site builds: `python scripts/build_docs_site.py` wrote 32 pages to `build/docs-site` with 0 broken internal links.
- [x] Honest reporting: synthetic no-win repeated in report, limitations, conclusions, paper, pitch, and one-pager.
- [ ] Tagged v0.1.0 and clean-machine download verification.
- [ ] 5 trial users with recorded install times.
- [ ] Demo video published; preprint citations verified and submitted; Zenodo DOI minted.
- [ ] GitHub Pages deployed; outreach sent (requires owner approval).
- [ ] Commit/tag created (requires explicit user request).

## Studio v1 UI upgrade

- [x] Multi-file SPA: `state.js`, `theme-boot.js` (pre-paint theme), `icons.js` (inline SVG set), `lib.js`, `ui.js` (primitives), `views.js` (all screens), `app.js` (event delegation, palette, shortcuts, forms, SSE), and `styles.css` (token-based design system).
- [x] Five themes (Aurora, Midnight, Graphite, Ember, Daylight), five accents, comfortable/compact density, and reduced-motion preferences persisted in `localStorage`.
- [x] Screens: Home, Mission Control, Session (plan/changes/proof/decisions/quota), Quota Map, Models & Providers, Router Lab, Deadline Planner, Insights, Extensions, Settings, Onboarding, Auth, command palette, help.
- [x] Deep-linkable routes via `#/<route>` with `popstate`/`hashchange` handling.
- [x] Verification: `node --test` 9 passed; headless Chrome rendered all 10 authenticated routes plus onboarding against live mock endpoints with 0 console JS errors; `pytest` 265 passed; `ruff`, `ruff format --check` (325 files), and `mypy` (118 files) clean.
- [ ] Human visual/accessibility review across themes and mobile breakpoints (screenshots still pending).

## Future days

- [x] PART_04: inputs, safe extraction, variables, project understanding
- [x] PART_05: router, classifier, cascade, verifier
- [x] PART_06: agents orchestration and handoff
- [x] PART_07: deadline planner, forecast, cost gate, privacy
- [x] PART_08: web application
- [x] PART_09: managed service, desktop shell, VS Code extension
- [x] PART_10: mobile, packaging, cross-platform
- [x] PART_11: evaluation, analytics, hardening (synthetic evaluation; live comparison pending)
- [x] PART_12: launch and business (materials prepared locally; external launch steps pending approval)
