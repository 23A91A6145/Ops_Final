# Daily log — 2026-11-30, Day 1

## Done

- Created repo `/home/cherry/Ops/ops` and copied all 13 plan files into `ops/plan/`.
- Generated `PRD.md`, `SPEC.md`, `AGENTS.md`, `DECISIONS.md`, `PLAN.md`, `MEMORY.md`, `README.md`, `LICENSE`.
- Generated research docs, business docs, Data Hub schema, Day 1/Day 2 inputs, and `docs/stall_log.md`.
- Generated Python package skeleton, CLI smoke test, config templates, CI workflow, and pre-commit config.
- Initialised git metadata and staged generated files. No commit was created.

## Verification

- `pytest -q`: 2 passed.
- `ruff check .`: All checks passed.
- `ruff format --check .`: 63 files already formatted.
- `mypy src/ops`: Success, no issues in 42 source files.
- `pre-commit run --all-files`: all configured hooks passed.
- `ops --version`: `0.1.0.dev1`.
- JSON and YAML examples parsed successfully.
- `data_hub/schema.sql` applied to an in-memory SQLite database; 7 tables created.
- `gitleaks` binary was not found locally; CI secret scan is configured.

## Not done

- OpenCode `/connect` and `/models` were not executed; no account/key was provided.
- Two different free models did not each complete a tested change; blocked on user model choices and accounts.
- Outside-user free-tier validation has not happened.
- Hugging Face credits and Cerebras limits remain unverified.
- No commit was created because commits require explicit user request.

## Blockers

- Missing user inputs: provider availability, local Ollama model, deadline, team/persona/competitor overrides.
- Installed OpenCode is `1.18.3`; public docs describe v2 config. Both config shapes are documented; live compatibility remains untested.
- Local Python is `3.14.4`; target is `3.12`. CI uses `3.12`.

## Tomorrow top 3

1. Complete `/health`, `/v1/models`, and OpenAI-compatible `/v1/chat/completions` skeleton in `src/ops/gateway/`.
2. Implement typed config loading for `ops.yaml` and `limits.yaml` with version gate helpers.
3. Implement mock provider plus mock quota tracker and add tests for routing metadata.

## Suggested commit message

`feat: scaffold ops day 1 foundations`

# Daily log — 2026-11-30, Day 2 / PART_02

## Done

- Completed pre-research for API contract, provider adapters, and production safety in `docs/research/part02_*.md`.
- Implemented typed config, OS keyring plus encrypted fallback, and CLI key commands.
- Implemented provider protocol, mock provider, OpenAI-compatible adapter, and provider registry.
- Implemented FastAPI gateway with `/healthz`, `/health`, `/v1/ops/version`, `/v1/ops/status`, `/v1/models`, and `POST /v1/chat/completions`.
- Implemented raw SSE streaming, OpenAI-shaped errors, tool-call chunk preservation, request ids, rate-limit headers, and pre-stream fallback.
- Implemented SQLite model catalogue, refresh runner, virtual model routing, and quota tracking.
- Added operator guides in `docs/guides/` and `docs/day02_conclusion.md`.

## Verification

- `pytest -q`: 28 passed.
- `ruff check .`: All checks passed.
- `ruff format --check .`: all files formatted.
- `mypy src/ops`: Success, no issues in 53 source files.
- `pre-commit run --all-files`: all configured hooks passed.
- Offline contract tests cover chat, SSE, tools, validation errors, fallback, secrets, quota, catalogue, and CLI.

## Not done

- No live provider request was made; no API key was provided.
- OpenCode was not connected to the gateway for a real task.
- The two-model stall test in `docs/stall_log.md` remains pending.
- 30-second demo clip remains blocked on live OpenCode validation.
- No commit was created because commits require explicit user request.

## Blockers

- Provider accounts, keys, and model names are still user inputs.
- Local Ollama model name is still unknown.
- Zen raw free relay remains UNKNOWN; current Console inference endpoint is configured instead.
- Hugging Face credits and Cerebras limits remain UNKNOWN.

## Tomorrow top 3

1. Fill provider-specific limits and observed model ids in `limits.yaml` and `inputs/day03_inputs.md`.
2. Connect installed OpenCode `1.18.3` to `ops serve --mock`, then to one real provider.
3. Implement the router/classifier layer with persisted decision records.

## Suggested commit message

`feat: implement ops gateway and provider adapters`

# Daily log — 2026-11-30, Day 3 / PART_03

## Done

- Recorded user decisions: offline/mock only, no deadline, manual/offline Data Hub, Ubuntu laptop constraints.
- Completed research in `docs/research/part03_quota_engine.md`, `part03_data_hub.md`, and `part03_priors_scheduling.md`.
- Implemented sourced YAML limits registry, persistent quota tracker, clock abstraction, usage/event store, concurrency guards, and exhaustion forecasts.
- Implemented five offline Data Hub ingesters, official source seed files, snapshot hashing, provenance viewer, stale viewer, and gated priors generation.
- Implemented task classifier, tie-only prior scoring, and explain records for every gateway decision.
- Added `ops quota` and `ops hub` CLI commands; collector remains disabled by default.
- Added Day 3 inputs, Data Hub guide, conclusion, and updated plan/memory/README.

## Verification

- `pytest -q`: 55 passed.
- `ruff check .`: All checks passed.
- `ruff format --check .`: all files formatted.
- `mypy src/ops`: Success, no issues in 69 source files.
- `pre-commit run --all-files`: all configured hooks passed.
- Offline tests cover quota persistence, exact reset boundaries, rolling windows, 429 blocking, expiry, concurrency, stale warnings, all five ingesters, priors output, news summary safety, snapshot hashes, classifier behavior, explain records, CLI schedule state, and gateway explain logging.

## Not done

- Live catalogue, limits, bench, and news collection were intentionally skipped by user choice.
- OpenCode dogfooding was skipped because no live gateway task was requested.
- No account-specific numeric limits were supplied; live numeric limits remain `UNKNOWN`.
- No commit was created because commits require explicit user request.

## Blockers

- Provider accounts, keys, and model names remain user inputs.
- Local Ollama model name is still unknown.
- Zen raw free relay remains UNKNOWN; Hugging Face credits and Cerebras limits remain UNKNOWN.

## Tomorrow top 3

1. Connect OpenCode `1.18.3` to `ops serve --mock` and complete one live two-model stall test.
2. Replace `UNKNOWN` seed limits with verified account-specific values and dates.
3. Implement PART_04 inputs, safe extraction, variables, and project understanding from `plan/PART_04.md`.

## Suggested commit message

`feat: implement quota engine and provenance data hub`

# Daily log — 2026-11-30, Day 4 / PART_04

## Done

- Completed research in `docs/research/part04_task_intake.md`, `part04_extraction.md`, `part04_indexing.md`, `part04_cost_gate.md`, `part04_privacy_gate.md`, and `part04_rollout.md`.
- Recorded user defaults and safety decisions in `inputs/day04_inputs.md`.
- Implemented project profile detection and `ops init` for Python, JS, Go, and Rust projects.
- Implemented `ops vars list|set|unset|import` with CLI/env/project/global/secret precedence and masked output.
- Implemented JSON base64 upload API, safe ZIP/TAR extraction, bounded session sandboxes, and manifests.
- Implemented native text, structured text, code, DOCX OOXML, degraded PDF, and image-skip extraction.
- Implemented safe symbol extraction, SQLite FTS5 indexing, OR-token retrieval, incremental updates, and optional hash embeddings.
- Implemented token-diet context assembly with untrusted evidence blocks, citations, deterministic ordering, and budget audits.
- Implemented task intake API/CLI with SQLite persistence, artifacts, and workspace containment.
- Generated three sample projects, upload fixtures including two demo zips, and ten recorded tasks with measured token savings.
- Updated `PLAN.md`, `MEMORY.md`, `README.md`, testing guide, gateway guide, and daily log.

## Verification

- `pytest -q`: 88 passed.
- `ruff check .`: All checks passed.
- `ruff format --check .`: all files formatted.
- `mypy src/ops`: Success, no issues in 81 source files.
- `pre-commit run --all-files`: all configured hooks passed with the activated virtual environment.
- Hostile archive tests cover zip-slip, symlink TAR members, compression bombs, nested archives, and size limits.
- Ten recorded tasks measured 68.2%–81.8% token savings against the naive all-chunks baseline.
- `ops vars list` masks secret values; no plaintext secret is written to variable files, SQLite, or repo fixtures.

## Not done

- Live provider validation was intentionally skipped under the offline/mock-only choice.
- Cost and privacy gates remain placeholders and are scheduled for PART_07.
- Real user GitHub projects and real private-folder preferences were not supplied; synthetic public-domain fixtures were generated instead.
- No commit was created because commits require explicit user request.

## Blockers

- Provider accounts, keys, and model names remain user inputs.
- Local Ollama model name is still unknown.
- Deadline remains unknown; routing stays accuracy-first.
- OpenCode live task and two-model stall test remain pending.

## Tomorrow top 3

1. Fill `inputs/day05_inputs.md` with 20 labelled example prompts for classifier tests.
2. Implement the PART_05 router cascade, classifier integration, and verifier boundary.
3. Keep all routing decisions explainable and offline-testable.

## Suggested commit message

`feat: implement safe inputs, indexing, token diet, and task intake`

# Daily log — 2026-12-01, Day 5 / PART_05

## Done

- Completed research in `docs/research/part05_routing.md` and `docs/research/part05_verifier_safety.md`.
- Recorded offline routing preferences, weights, verifier commands, and 20 labelled prompts in `inputs/day05_inputs.md`.
- Implemented hard-constraint filtering, rule/prototype classification, weighted scoring, expiry/quota pressure, and per-term explanations.
- Implemented seeded Thompson sampling, optional calibrated success prediction, and persisted bandit/model stats.
- Implemented L0–L3 cascade planning, escalation reasons, decision JSONL enrichment, `ops explain`, and the decisions API.
- Implemented the sandboxed verifier runner, tool-output parsers, `ops verify`, and the verifier API.
- Wired router, cascade, verifier, and explanation records into gateway chat and streaming responses.
- Generated router evaluation notebook and raw reports for classifier and bandit results.
- Fixed Python profile inference to use `python -m pytest -q`, prepended the active interpreter bin to verifier `PATH`, and handled quiet pytest success summaries.

## Verification

- `pytest -q`: 113 passed.
- `ruff check .`: All checks passed.
- `ruff format --check .`: all files formatted.
- `mypy src/ops`: Success, no issues in 86 source files.
- `pre-commit run --all-files`: all configured hooks passed with the activated virtual environment.
- Classifier: 20/20 correct on `tests/fixtures/part05_labelled_prompts.json`.
- Router eval seed 7, 900 tasks: bandit 0.7989 tasks-per-quota, greedy posterior 0.7789, fixed order 0.6022, round robin 0.5944.
- Smoke eval: `python -m ops.eval.run --suite smoke --mock` returns `status=pass`.
- Smoke verify: `ops verify --root fixtures/projects/python_lib --check test` returns `passed=true` with summary `pytest: passed`.

## Not done

- OpenCode `ops/auto` multi-model step validation was intentionally skipped under offline/mock-only scope.
- Live provider validation was intentionally skipped; no API keys were provided.
- Real captured agent conversations for `inputs/day06_inputs.md` were not supplied.
- Full cost and privacy gates remain scheduled for PART_07.
- No commit was created because commits require explicit user request.

## Blockers

- Provider accounts, keys, and model names remain user inputs.
- Local Ollama model name is still unknown.
- Deadline remains unknown; routing stays accuracy-first.
- Zen raw free relay, Hugging Face credits, and Cerebras limits remain UNKNOWN.

## Tomorrow top 3

1. Create `inputs/day06_inputs.md` from ten sanitised real agent conversations, or generate synthetic handoff fixtures if offline-only remains in force.
2. Implement PART_06 agent orchestration and handoff checks around the router and verifier boundary.
3. Keep all model switches and verification outcomes explainable across agent steps.

## Suggested commit message

`feat: implement explainable router cascade and sandboxed verifier`

# Daily log — 2026-12-01, Day 6 / PART_06

## Done

- Completed research in `docs/research/part06_orchestration.md`, `part06_handoff_compaction.md`, `part06_tool_formats.md`, and `part06_research_safety.md`.
- Recorded synthetic conversation fixtures, permissions, research allow-list, memory preferences, and offline constraints in `inputs/day06_inputs.md`.
- Implemented the agent framework: permissions, per-agent budgets, cancellation, event bus, checked model calls, Planner, Reviewer, Researcher, Memory, Monitor, and the orchestrator state machine.
- Implemented SQLite WAL checkpoints with patch files, resume, cancellation, and session inspection.
- Implemented context compaction, OpenAI/Gemini/text-JSON tool normalisation, and the forced-limit-resume demo.
- Wired agent, checkpoint, memory, and research endpoints into the gateway and added `ops agent`, `ops memory`, and `ops checkpoint` commands.
- Fixed the tool-result round trip to accept normalised `ToolResult` objects, preserve `is_error` through OpenAI, and build Gemini results from results rather than call dicts.
- Added `CompactReport.saved_chars`, reset the agent budget and cancellation token on resume, deduplicated reported switches, and fixed the gateway verifier payload key.
- Added `--mock` to agent and memory CLI commands so the offline path works without a config file.

## Verification

- `pytest -q`: 143 passed.
- `ruff check .`: All checks passed.
- `ruff format --check .`: all 189 files formatted.
- `mypy src/ops`: Success, no issues in 96 source files.
- `pre-commit run --all-files`: ruff, format, mypy, and pytest hooks passed.
- Tool fixtures: 9 valid round trips, 1 malformed fixture rejected.
- Compaction: 348 to 208 tokens, 40.2% reduction, 69 messages dropped.
- Forced-limit demo: provider A fails 3 times, provider B completes 3 calls, 4 checkpoints, verification passes, 359 tokens.

## Not done

- Live provider validation and a live free-tier 429 remain blocked by offline/mock-only scope.
- A real gateway `kill -9` test was not run; resume is covered at the store/orchestrator boundary.
- The ten conversations are synthetic sanitised fixtures, not captured production logs.
- No commit was created because commits require explicit user request.

## Blockers

- Provider accounts, keys, and model names remain user inputs.
- Local Ollama model name is still unknown.
- Real deadlines, daily paid cap, private paths, and provider training notes remain user inputs for PART_07.
- Zen raw free relay, Hugging Face credits, and Cerebras limits remain UNKNOWN.

## Tomorrow top 3

1. Implement step estimation, deadline scheduling, and re-planning with p50/p90 ETA and confidence.
2. Add exhaustion forecasting, cost gate, privacy filter, and `ops/private`.
3. Keep every ETA and forecast labelled as an estimate; never call paid models in `free_only`.

## Suggested commit message

`feat: implement agent orchestration, checkpointing, and tool handoff`

# Daily log — 2026-12-01, Day 7 / PART_07

## Done

- Completed research in `docs/research/part07_deadline_scheduling.md`, `part07_forecast_calibration.md`, and `part07_cost_privacy.md`.
- Added planner, forecast, report, gate, and privacy config plus storage paths; updated `ops.yaml.example` and added `provider_training.yaml.example`.
- Implemented `planner/estimate.py` with task-type heuristics, file-size priors, history medians, shrinking safety multiplier, and p50/p90 distributions.
- Implemented `planner/deadline.py` per Appendix A.4: feasible options, wait-for-reset, min finish/risk/cost choice, simulated quota consumption, ETA, confidence, risks, options, and re-planning after drift.
- Extended `quota/forecast.py` with EWMA request rates, p50/p90 exhaustion ETA, Poisson probability before reset, cold-start flags, and replay backtests.
- Implemented `gate/cost_gate.py` with free-only/ask-before-paid/paid-allowed modes, session consent TTL, persistent UTC-daily cap, and mode-change refusal during an active run.
- Implemented `gate/privacy.py` with training policies, private path classification, unsafe `unknown`/`feedback` handling, `ops/private`, and free-model banners.
- Wired privacy into router candidate filtering and decision tokens into `explain` records.
- Implemented `report/savings.py` with a documented single-model counterfactual, switch reasons, escalations, and estimated time saved.
- Added gateway endpoints `POST /v1/ops/plan`, `GET /v1/ops/forecast`, `GET/POST` gate endpoints, `GET /v1/ops/private`, and `GET /v1/ops/savings`.
- Added CLI commands `ops plan`, `ops forecast`, `ops private`, `ops report`, and `ops gate status|consent|estimate`.
- Generated `docs/day07_conclusion.md`, `eval/notebooks/part07_deadline.md`, `docs/api/plan.md`, `SPEC.md` Apps contract, `inputs/day08_inputs.md`, and updated README/MEMORY/PLAN/guides.
- Fixed the PART_07 report test import so the pre-commit `pytest` executable loads the calibration module without `PYTHONPATH`.

## Verification

- `pytest -q`: 184 passed; PART_07 subset 41 passed.
- `ruff check .`: All checks passed.
- `ruff format --check .`: all files formatted.
- `mypy src/ops`: Success, no issues in 99 source files.
- `pre-commit run --all-files`: ruff, format, mypy, and pytest hooks passed.
- Deadline scenarios: 2h/20 requests feasible at 170.4s p50; 45m/8 requests feasible at 188.9s p50; 15m/2 requests infeasible with four options.
- Forecast backtest fixture: 4 samples, MAE 149.66s, calibration error 0.0.
- Calibration fixture: Brier 0.171097 -> 0.166984; ECE 0.083062 -> 0.063747.
- `ops.yaml.example` loads as a valid `AppConfig`.

## Not done

- No real provider, account, API key, network call, or live 429 was used.
- Real deadline scenarios, private paths, daily paid cap, and provider training notes are still user inputs.
- Isotonic calibration is researched but not implemented; Platt scaling is implemented.
- Token exhaustion uses the request-rate proxy; token-specific smoothing is deferred.
- No commit was created because commits require explicit user request.

## Blockers

- Provider accounts, keys, and model names remain user inputs.
- Local Ollama model name is still unknown.
- Most provider training policies remain `unknown` until current sourced terms are supplied.
- Zen raw free relay, Hugging Face credits, and Cerebras limits remain UNKNOWN.

## Tomorrow top 3

1. Build the web Studio shell, API client, and onboarding using `docs/api/plan.md` and `inputs/day08_inputs.md`.
2. Render plan table, ETA p50/p90, confidence, risks, paid approval, and at-risk options honestly.
3. Add local accounts and the live dashboard without exposing keys or treating estimates as guarantees.

## Suggested commit message

`feat: implement deadline planning, exhaustion forecasts, and cost privacy gates`

# Daily log — 2026-12-02, Day 8 / PART_08

## Done

- Completed research in `docs/research/part08_studio_ui.md`, `part08_auth_sessions.md`, and `part08_realtime_and_quality.md`.
- Built the zero-build Studio SPA in `web/studio/` with dashboard, onboarding, tasks, plan, providers, settings, and reports views; served by FastAPI at `/app` with SPA fallback and self-only CSP.
- Added local auth: PBKDF2-HMAC-SHA256, HttpOnly sessions, CSRF headers, first-run admin, five-failure lockout, SQLite WAL storage, and local CLI password reset.
- Added Studio APIs for auth, onboarding, dashboard, actions, settings, provider configuration checks, reports, and SSE snapshots.
- Added dashboard controls for pause, resume, pin, unpin, force-switch, and paid approval, plus task listing.
- Fixed lockout persistence so failure records commit even when authentication raises.
- Fixed Studio bootstrap so auth-disabled mode opens the app instead of blocking on the accounts-disabled panel.
- Generated `docs/day08_conclusion.md`, `docs/guides/studio.md`, `inputs/day09_inputs.md`, and updated README/MEMORY/PLAN/gateway guide.

## Verification

- `pytest -q`: 193 passed; PART_08 auth/Studio subset 9 passed.
- `ruff check .`: All checks passed.
- `ruff format --check .`: all 221 files formatted.
- `mypy src/ops`: Success, no issues in 102 source files.
- `pre-commit run --all-files`: ruff check, format, mypy, and pytest hooks passed.
- `node --check`: app.js, api.js, state.js, and lib.js clean.
- `node --test tests/lib.test.js`: 5 passed.

## Not done

- Playwright onboarding-to-decision flow and Lighthouse accessibility >= 90 were not run; no browser harness is available offline.
- Screenshots at 1440 px and mobile width were not captured.
- Task uploads and agent runs are API-driven; the Studio task screen covers creation and visibility.
- Reports use tables/JSON blocks rather than charts.
- No live provider, account, API key, network call, or timed human usability session was used.
- No commit was created because commits require explicit user request.

## Blockers

- Real brand assets, final UI copy, and user-story validation remain user inputs.
- Provider accounts, keys, and model names remain user inputs.
- Local Ollama model name is still unknown.
- Zen raw free relay, Hugging Face credits, and Cerebras limits remain UNKNOWN.
- Browser-based accessibility and end-to-end measurement need a local browser harness.

## Tomorrow top 3

1. Implement managed gateway start/stop/status/logs and `ops doctor` with redacted diagnostics.
2. Build the Tauri desktop shell with tray, notifications, and safe Studio launch on Ubuntu GNOME/Wayland.
3. Add the VS Code status bar and plan panel, plus the OpenCode/Cline/Continue/Aider compatibility guide.

## Suggested commit message

`feat: add local Studio with accounts, live dashboard, and reports`

# Daily log — 2026-12-02, Day 9 / PART_09

## Done

- Completed research in `docs/research/part09_desktop_packaging.md`, `part09_cli_diagnostics.md`, and `part09_vscode_extension.md`.
- Implemented `ops/service.py`: detached gateway start/stop/status/logs, JSON pid metadata, `/proc` command verification, port conflicts, `/healthz` probing, log rotation, and graceful SIGTERM→SIGKILL shutdown.
- Added `ops start|stop|logs|version|update|completion|purge|eval`, rewrote `doctor` and `status`, and kept argparse as the runtime parser.
- Added `ops update --check` with a `.ops/update.json` ETag cache, no silent download, and `ops version --json` with CI/git commit and build date.
- Added redacted diagnostics: `ops doctor --preview` and `--bundle` (0600 zip with manifest, README, config, logs, service state, and versions).
- Built the Tauri 2 desktop shell source: main window, tray, managed sidecar launch, deep links, single instance, autostart, notifications, CSP, capabilities, icons, and `scripts/build-sidecar.py`.
- Built the VS Code extension: status bar, decisions, deadline plan panel, pin/model/mode commands, Studio launch, Start/Stop/Doctor terminals, workspace profile, SSE with polling fallback, loopback validation, and SecretStorage session.
- Exposed mode, gate, paused, and pinned session state on `/v1/ops/status` for desktop and editor clients.
- Wrote `docs/guides/connect-agents.md` with exact OpenCode, Cline, Continue, and Aider snippets plus honest verification labels.
- Generated `docs/day09_conclusion.md`, `docs/guides/desktop.md`, `docs/guides/vscode.md`, `inputs/day10_inputs.md`, and updated README/MEMORY/PLAN.

## Verification

- `pytest -q`: 213 passed.
- `ruff check .`: All checks passed.
- `ruff format --check .`: all 240 files formatted.
- `mypy src/ops`: Success, no issues in 107 source files.
- `cargo fmt --check` on the Tauri crate: clean.
- Studio `node --check`: clean; `node --test`: 5 passed.
- VS Code extension: TypeScript compile clean; 6 gateway-client tests passed; `.vsix` packaged (`ops-adaptive-model-optimizer-0.1.0.vsix`).
- Live mock service: `ops start --mock --port 18879` -> healthy -> `ops status` -> `ops stop`.
- Diagnostics: preview showed checks; bundle produced a 7-file 0600 zip.
- `cargo check` reached `glib-sys` and stopped because this container lacks `glib-2.0.pc`; no native desktop binary was produced.

## Not done

- Full Tauri build and Ubuntu GNOME/Wayland tray, notification, deep-link, and autostart run.
- VS Code webview/commands exercised inside a running VS Code window; only compile and mocked protocol tests.
- Live Cline, Continue, and Aider sessions; OpenCode is installed but no live routed task was recorded.
- Screenshots/recordings for the desktop tray, VS Code panel, and CLI.
- Windows/macOS desktop builds and signing.
- Live provider validation, accounts, keys, and paid calls remain out of scope.
- No commit was created because commits require explicit user request.

## Blockers

- Missing Ubuntu native build packages for Tauri: WebKitGTK, GTK, AppIndicator, librsvg, and glib pkg-config metadata.
- No Windows/macOS VM or host confirmed.
- No Android device/AVD or private tunnel choice for Day 10 yet.
- Provider accounts, keys, model names, and numeric limits remain user inputs.
- Real private paths, paid cap, and training-policy notes remain user inputs.

## Tomorrow top 3

1. Build a portable Linux archive plus install/uninstall scripts, checksums, and a clean-container smoke test.
2. Add release CI for artifacts, SBOM, dependency audits, and honest tested/experimental labels.
3. Prototype the Android PWA/remote path without caching secrets; record device and tunnel constraints.

## Suggested commit message

`feat: add managed service, desktop shell, and VS Code extension`

# Daily log — 2026-12-02, Day 10 / PART_10

## Done

- Added `ops/paths.py` with a single resource resolver (`sys._MEIPASS`, `OPS_RESOURCE_ROOT`, repo root) and migrated gateway Studio, Data Hub schema/fixtures/seed, and version/git handling.
- Fixed frozen service relaunch to use the bundled entrypoint, and made venv/source installs ship `web/` + `data_hub/` via `share/ops` and `OPS_RESOURCE_ROOT`.
- Added Linux packaging (`scripts/package_linux.sh`), install/uninstall scripts, `SHA256SUMS`, and a package README.
- Added Windows and macOS best-effort packaging plus PowerShell install/uninstall, labelled EXPERIMENTAL.
- Added `.github/workflows/release.yml`: tag-triggered matrix builds, artifact smoke tests, CycloneDX SBOM, pip-audit/npm audit, SHA256SUMS, and GitHub Release publishing.
- Added `scripts/update_downloads.py` and generated `web/site/downloads.json`.
- Turned Studio into an installable PWA: `manifest.webmanifest`, 192/512 icons, static-shell-only service worker, icon/theme links, and `worker-src`/`manifest-src` CSP.
- Enforced remote safety: non-loopback binds require `server.password`; requests need HTTP Basic auth (except `/healthz`), with a 10/minute per-client failure limit. Wrote `docs/guides/remote.md`.
- Added `ops doctor --disk`, trace rotation (5 MiB × 3), and `ops purge --traces --older-than DAYS`.
- Added 16 PART_10 tests; wrote `docs/day10_conclusion.md`, `inputs/day11_inputs.md`, and updated README/MEMORY/PLAN/CI.

## Verification

- `pytest`: 229 passed.
- `ruff check .`: All checks passed.
- `ruff format --check .`: all 249 files formatted.
- `mypy src/ops`: Success, no issues in 110 source files.
- Studio `node --check` (including service worker): clean; `node --test`: 5 passed.
- Linux source archive: `dist/ops-0.1.0.dev1-linux-x86_64.tar.gz`; `sha256sum -c SHA256SUMS` passes.
- Source install into a temporary prefix; `ops --version` returns `0.1.0.dev1`.
- Live source-install smoke: `ops start --mock --port 18896` -> `/healthz` 200 -> `/app/` 200 -> service worker 200 -> manifest 200 (`application/manifest+json`) -> `/v1/ops/status` 200 -> `ops stop`.
- Remote gate smoke: `/healthz` 200; `/v1/ops/status` 401 without Basic auth and 200 with; `/app/` 401 without. No-password `0.0.0.0` bind exits with a clear error.
- `ops doctor --disk` on the installed copy: app 1.8 MiB, database 100 KiB, indexes 56 KiB, traces 899 B, models 0 B; within the 200 MB app target.
- Workflow YAML parsed successfully; `ci.yml` gained a source-package install job.

## Not done

- PyInstaller was not installed here, so only the source Linux archive was built; the release CI covers the bundled path.
- The "clean Ubuntu" check used a temporary prefix on this host, not a fresh container/VM.
- Windows/macOS archives and the release matrix were not executed on real runners.
- No Android device/AVD or tunnel was available; the PWA was not installed on a phone.
- Optional APK/TWA wrapper was cut per the plan.
- Native Tauri build remains blocked by missing `glib-2.0.pc`/WebKitGTK.
- No commit was created because commits require explicit user request.

## Blockers

- Missing native Tauri packages in this container.
- No Windows/macOS test hosts or VMs.
- No Android device/emulator or private tunnel choice.
- PyInstaller not installed in the offline environment.

## Tomorrow top 3

1. Pre-register `eval/PREREGISTRATION.md` with the model pool, budgets, metric, and statistics.
2. Author/freeze the 30–40 task suite and start the resumable outcome-matrix run with mock/available models.
3. Build the replay simulator and baselines, then run security/chaos tests alongside the long matrix job.

## Suggested commit message

`feat: add packaging, PWA, secure remote gate, and disk audit`

# Daily log — 2026-12-02, Day 11 / PART_11

## Done

- Froze a 30-task local evaluation suite with starter/reference code, hidden tests, timeouts, difficulty labels, and SHA-256 verification.
- Added the resumable outcome-matrix runner, seeded replay simulator with eleven baselines/arms, dependency-free paired statistics, CSV/Markdown tables, SVG figures, and a one-command report generator.
- Generated a 270-row synthetic matrix (30 tasks × 3 mock models × 3 repeats), 44 replay summaries, and `docs/reports/part11.md`.
- Added Studio/API analytics for success by task type/model, switches, quota utilisation, savings, and ETA accuracy; export is opt-in, preview-first, and redacted.
- Hardened provider URL validation, verifier path handling, Studio headers/body size, and analytics auth/CSRF; added chaos coverage for corrupt logs, 429 storms, and matrix resume.
- Added the performance harness and recorded routing p95, startup, and peak RSS against targets.
- Wrote `docs/LIMITATIONS.md` and `docs/day11_conclusion.md`; updated README/MEMORY/PLAN/preregistration.

## Verification

- `pytest`: 254 passed.
- `ruff check .`: All checks passed.
- `ruff format --check .`: all 279 files formatted.
- `mypy src/ops`: Success, no issues in 118 source files.
- Suite verification: valid, 30 tasks, expected hash equals actual.
- Synthetic evaluation: Ops 0.700 vs best-single 0.900 at 25 requests/day (relative -22.2%, CI [-0.433, -0.100], Holm p 0.125); both 1.000 at 50/100/200. Result is **no win**.
- Performance: routing p50 35.175 ms / p95 37.944 ms, startup 51.166 ms, peak RSS 107.41 MiB; all targets pass on this host. Fixed the harness to use Linux `VmHWM` because Python 3.14 `ru_maxrss` was wrong here.

## Not done

- No real model pool, provider accounts, keys, numeric quotas, reset windows, or paid reference were available; all evaluation rows are synthetic.
- The planned live 10-20 task comparison and optional public-benchmark subset were not run.
- Analytics UI was API-tested, not browser- or screen-reader-tested.
- No external penetration test, clean container/VM, Windows/macOS runner, or Android device run was performed.
- No commit was created because commits require explicit user request.

## Blockers

- Real model identifiers, account readiness, sourced limits, and paid-budget decision remain user inputs.
- Live comparison requires provider accounts and explicit consent for any spend.
- Clean platform test hosts and a browser harness remain unavailable.

## Tomorrow top 3

1. Fill real Day 11 inputs or explicitly accept a synthetic-only evaluation for the launch narrative.
2. Prepare the Day 12 launch/business materials without claiming a benchmark win.
3. Decide whether to run a small live comparison before any public claim.

## Suggested commit message

`feat: add evaluation pipeline, analytics, and hardening checks`

# Daily log — 2026-12-02, Day 12 / PART_12

## Done

- Added a stdlib docs/download site builder (`scripts/build_docs_site.py`) generating 32 pages from existing Markdown plus a download page from `web/site/downloads.json`; added 5 unit tests.
- Added the GitHub Pages workflow `.github/workflows/docs.yml` (build + `upload-pages-artifact` + `deploy-pages`).
- Wrote new guide pages: home, quickstart, free-vs-paid, routing, deadline planner, privacy, troubleshooting, API reference, and a research index.
- Added release metadata: `CHANGELOG.md`, `SECURITY.md`, `CONTRIBUTING.md`, `CODE_OF_CONDUCT.md`, `CITATION.cff`, `.zenodo.json`, `THIRD_PARTY_NOTICES.md`.
- Wrote the preprint draft `paper/ops.md` with `[CITE]` markers and a submission checklist `paper/README.md`.
- Built the business package: 10-slide `business/pitch_deck.md`, `business/one_pager.md`, `business/demo_script.md`, `business/dataroom/` (index, architecture, evaluation, metrics, team template, legal, dependencies), `business/outreach_list.md` (20 targets), and `business/plan_30_60_90.md`.
- Wrote `docs/retro_day12.md`, `docs/day12_conclusion.md`, `docs/final_conclusion.md`, and `inputs/day12_inputs.md`; updated README/MEMORY/PLAN/CHANGELOG.

## Verification

- `pytest`: 265 passed (254 existing + 5 docs-site + 6 preflight tests).
- `ruff check .`: All checks passed.
- `ruff format --check .`: all 325 files formatted.
- `mypy src/ops`: Success, no issues in 118 source files.
- `python scripts/build_docs_site.py`: wrote 32 pages to `build/docs-site`, 0 broken internal links.
- Honest reporting: the synthetic no-win result (Ops 0.700 vs best-single 0.900 at 25 requests/day; ties at 50/100/200) is repeated in the report, limitations, conclusions, paper, pitch, and one-pager.

## Not done

- Trial users, install times, and quotes: no users were available.
- Demo video: script only, not recorded.
- Release v0.1.0 tag/publish and clean-machine download verification: not done; requires explicit owner approval and no commit/tag was created.
- GitHub Pages not deployed; enabling Pages is a repository setting.
- Preprint not submitted; `[CITE]` markers are unverified; no Zenodo DOI.
- Outreach not sent.

## Blockers

- External actions need accounts, real people, and owner approval.
- Team names, ownership split, and project mailbox are `UNKNOWN`.

## Tomorrow top 3

1. Recruit 5 trial users and record install time and first-task success.
2. Prepare a clean machine, tag v0.1.0, and verify checksums (after approval).
3. Verify paper citations, mint a DOI, and submit the preprint.

## Suggested commit message

`docs: add launch site, release metadata, preprint, and business package`

# Day 12 (continued) — completion pass

## Done

- Added `docs/ACTION_PLAN.md`: the master what-to-do-now guide with decisions, accounts/keys matrix, per-phase commands, expected outputs, timelines, gates, and a do-not-do list.
- Added `docs/guides/provider-onboarding.md` for all 9 providers (Ollama, Zen, Groq, Gemini, OpenRouter, NVIDIA, Hugging Face, Cerebras, mock), with key storage, config blocks, and smoke tests.
- Added `docs/OPERATOR_RUNBOOK.md`, `docs/RELEASE_CHECKLIST.md`, `docs/SUPPORT.md`, `docs/FAQ.md`, and `docs/GLOSSARY.md`; linked them in the docs nav.
- Added `scripts/preflight.py` (stdlib only, never prints secret values) and `tests/unit/test_preflight.py` (6 tests).
- Added GitHub issue templates, a pull-request template, and Dependabot config.
- Expanded `ops.yaml.example` to all providers with source URLs; cleaned `.env.example` to the real env names and added `OPS_KEYSTORE_PASSWORD`.
- Docs builder now copies linked SVG/image assets into `assets/` and normalises underscore links; PART_11 report figure links now resolve relative to the report.
- Updated README/MEMORY/PLAN/CHANGELOG/FAQ/counts for the completion pass.

## Verification

- `pytest`: 265 passed (5 docs-site + 6 preflight tests).
- `ruff check .`: All checks passed.
- `ruff format --check .`: all 325 files formatted.
- `mypy src/ops`: Success, no issues in 118 source files.
- `python scripts/build_docs_site.py`: wrote 32 pages with 0 broken internal links.
- `python scripts/preflight.py`: 0 failed, 10 warnings (missing local configs and optional keys), exit 0.

## Not done

- No commit, tag, Pages deployment, provider key, live run, trial user, demo video, DOI, arXiv submission, or outreach. These need explicit approval, accounts, or people.

## 2026-12-20 — React route completion and authenticated a11y gate

- Implemented the four remaining documented React pages against real gateway contracts/SDK: `/models` (providers, catalogue, capabilities), `/planner` (validated deadlines, estimates, risks, paid boundary), `/insights` (redacted analytics, savings/calibration, opt-in-gated export preview), and `/extensions` (connection details, config examples, bundled sources, planned surfaces).
- Added `apps/web/src/test/p07-p14-pages.test.tsx` and extended the Playwright system-Chrome smoke to cover all four routes.
- Fixed the a11y runner to start a temporary authenticated gateway, sign up an owner, and complete onboarding before auditing; added keyboard focusability to the scrollable models table. Result: 54 authenticated combinations, 0 violations, 0 horizontal overflow.
- Closed the remaining `ruff` import-order finding in the SQLite lifecycle test.

### Verification

- Python: 395 passed, 1 skipped; 84.64% coverage with `-W error::ResourceWarning`; ruff check/format pass (451 files); mypy 139 files pass.
- Web: typecheck/lint/build pass; 39 tests in 10 files pass (65.2/55.54/63.14/65.16 coverage).
- Studio: 31 tests pass. Playwright system-Chrome smoke: 1 passed.
- A11y: 54 authenticated combinations, 0 axe violations, 0 overflow (`build/a11y/report.json`).

### Not done / limits

- No live external provider smoke, GitHub Actions execution, OS sandbox/pentest, staging deploy/rollback, native desktop/VS Code packaging, commit, tag, or release. `ComingSoonPage.tsx` is unused and retained pending explicit cleanup approval.


## 2026-12-20 — Studio control persistence and `/api/v1` bounded mutations

- Added `src/ops/gateway/studio_store.py` and wired `GatewayState` so workspace-scoped Studio controls and action history persist in SQLite (`studio_controls`, `studio_actions`). Force-switch consumption and unpin now survive restart; the legacy in-memory attributes remain synchronized for existing readers/tests.
- Added `src/ops/gateway/idempotency.py` and `/api/v1` write endpoints: `POST /api/v1/runs` (task creation via `TaskService`, 201) and `POST /api/v1/approvals/{approval_id}/decision` (approval state machine, 200). Both require authenticated workspace context + CSRF where auth is enabled, enforce developer role, and delegate to the existing services.
- `Idempotency-Key` support: workspace/method/path-scoped SQLite replay cache with request payload hashing, `Idempotency-Replayed: true` on replays, `409 idempotency_conflict` when a key is reused with a different payload, and problem+json errors for validation/conflict paths.
- Added `tests/unit/test_studio_persistence.py` and `tests/unit/test_api_v1_mutations.py` (4 focused tests) covering restart persistence, workspace isolation, CSRF/role checks, idempotent replays/conflicts, approval transitions, and cross-workspace 404s.
- Updated status/architecture/API docs to reflect the new bounded capability and keep remaining gaps explicit (physical `runs`/`conversations`/`messages` cutover, remaining façade mutations, Postgres runtime).

### Verification

- Python: 399 passed, 1 skipped; 84.82% coverage with `-W error::ResourceWarning`; ruff check/format pass (455 files); mypy 141 files pass.
- Focused suites: Studio persistence + API v1 mutations 4 passed; auth/P06/studio/CLI adjacent suites 46 passed.
- Web: typecheck/lint/build pass; 39 tests in 10 files pass. Studio: 31 tests pass. Docs site: 34 pages built. A11y: 54 authenticated combinations, 0 violations/overflow. Playwright system-Chrome smoke: 1 passed. External blockers unchanged. No commit, tag, or release action.


## 2026-12-20 — Final acceptance completion pass

- Re-verified the full local gate battery on the current worktree: Python 407 passed / 1 skipped, 84.96% coverage (`-W error::ResourceWarning`); ruff check/format (465 files); mypy (146 files); web 41 tests in 11 files (66.94/56.61/65.26/66.88 coverage) + typecheck/lint/build; Studio 31; VS Code 6; docs 34 pages; a11y 58 authenticated combinations (0 violations/overflow); CDP smoke 12 steps; Playwright system-Chrome smoke 1 passed; `npm audit --omit=dev --audit-level=high` 0 vulnerabilities; PostgreSQL migration smoke `ok` on ephemeral `postgres:16-alpine`; Linux source package archive + `SHA256SUMS` verified.
- Drove the complete auth/account journey live on an isolated temp gateway (`15/15`): first-run owner signup → session → project create/list → email verify single-use → forgot-password `recover` out-of-band → CLI `auth reset` change → old password 401 → new sign-in 200 → server restart → sign-in/project/email-verified persisted.
- Closed the visible UX gap: Studio sign-in now shows a plain `Forgot password?` disclosure with the local `ops auth reset --email` command (`web/studio/views.js`, `styles.css`, `views.test.js`); first-run signup shows no recovery hint.
- Reconciled stale snapshot counts (`399 / 84.82% / 455 / 141`, `463 files`) to the authoritative `407 / 84.96% / 465 / 146` across `PROJECT_STATUS.md`, `REMAINING_WORK.md`, `CLEANUP_PLAN.md`, `CURRENT_STATE_AUDIT.md`, `FEATURE_COMPLETION_MATRIX.md`, `FINAL_ACCEPTANCE_REPORT.md`, and docs (`current-state`, `acceptance-criteria`, `roadmap`, `feature-matrix`, `TEST_RESULTS`, `QUALITY_GATES`, `P11_P13_EVIDENCE_MATRIX`).
- External blockers unchanged: GitHub Actions not executed for this dirty worktree; live external-provider smoke/embedding quality, PostgreSQL runtime, OS sandbox/pentest, staging deploy/rollback, and native desktop packaging remain unverified. No commit, tag, push, publish, or deploy performed.


## 2026-12-20 — Startup repair, cleanup, and full lifecycle verification

- Executed the approved cleanup: removed unused `apps/web/src/pages/ComingSoonPage.tsx`, deleted generated `apps/web/coverage/`, added `coverage/` to `.gitignore`, and updated `TECHNICAL_DEBT.md` to record the removal (the earlier "retained pending explicit cleanup approval" note is historical).
- Repaired startup defects found in the final audit: root `package.json` `dev` now runs `bash scripts/dev.sh`; missing configuration emits an actionable `config file not found` error without a traceback; `ops restart` preserves recorded host/port/mock mode; a healthy unmanaged/foreground gateway is detected and never duplicated or killed. Regression coverage lives in `tests/unit/test_startup_lifecycle.py`, `tests/unit/test_part09_service.py`, and `tests/unit/test_config.py`; guides/runbook updated.
- Added `scripts/live_lifecycle_acceptance.py`: disposable temp gateway + local OpenAI-compatible stub provider exercising a full isolated application lifecycle. Latest run: **24/24 checks passed** across signup, onboarding, project/files, key store/list/test without exposing secret, models catalog, provider probe + catalog upsert, plan, task, agent run pausing at `AWAITING_APPROVAL`, approval record/decision, resume apply + verification passed, workspace rollback, verify project, memory (trusted/untrusted) + index/search, workflows + release-gate decision, quota/forecast, reports/savings, settings/export boundary, auth reset, and restart persistence.
- Re-ran the complete local verification after these changes. Authoritative counts supersede the prior entry: **Python 415 passed / 1 skipped, 84.97% coverage** (`-W error::ResourceWarning`); ruff check/format **467 files**; mypy 146 files; **web 41 tests in 11 files, coverage 67.00/56.61/65.44/66.95**; typecheck/lint/build, Studio 31, VS Code 6, docs 34 pages, a11y 58 combinations (0 violations/overflow), CDP 12 steps, Playwright system-Chrome smoke 1 passed, `npm audit` 0 vulnerabilities, PostgreSQL migration smoke `ok` on ephemeral `postgres:16-alpine`, Linux source package + `SHA256SUMS` verified.
- Reconciled counts and current-state claims across `README.md`, `FINAL_ACCEPTANCE_REPORT.md`, `PROJECT_STATUS.md`, `CURRENT_STATE_AUDIT.md`, `FEATURE_COMPLETION_MATRIX.md`, `REMAINING_WORK.md`, `CLEANUP_PLAN.md`, `docs/product/{acceptance-criteria,roadmap,feature-matrix}.md`, `docs/progress/TEST_RESULTS.md`, `docs/architecture/current-state.md`, and `docs/release/{P11_P13_EVIDENCE_MATRIX,QUALITY_GATES}.md`, including the new lifecycle verification row and startup/cleanup evidence.
- External blockers unchanged: GitHub Actions not executed for this dirty worktree; live external provider/embedding quality, PostgreSQL runtime, OS sandbox/pentest, staging deploy/rollback, and native desktop packaging remain unverified. No commit, tag, push, publish, or deploy performed.
- Updated `FEATURE_COMPLETION_MATRIX.md` stale rows (Studio tests 31, a11y 58, Projects UI, embeddings, plus startup and isolated lifecycle rows).
- Refreshed remaining current-state references in `P13_GATE.md` post-gate note, `docs/product/acceptance-criteria.md` (58 a11y combos), and `docs/release/P11_P13_EVIDENCE_MATRIX.md`; superseded historical snapshots keep their dated snapshots with explicit superseded headers.


## 2026-12-20 — Account export, React server settings, Mission task board, and workspace-root isolation

- Added `GET /v1/ops/account/export` (`src/ops/gateway/studio.py`) returning schema `ops.account-export.v1` for the signed-in session: account, onboarding/settings preferences, workspace-scoped projects (including archived), tasks, project memory entries (`ProjectMemoryStore.list_all_entries`), workflow snapshots, and explicit redactions. Password hashes, session/reset tokens, API keys/provider credentials, other workspace members/workspaces, and server files outside the workspace are excluded. Added `tests/unit/test_account_export.py` covering auth requirement, scoped data inclusion, secret absence, and cross-workspace exclusion.
- Extended contracts/SDK with `AccountExportResponse`, `API_PATHS.accountExport`, and `OpsClient.exportAccount()`. Refactored React `/settings` to include a server settings form (mode select `free_only`/`ask_before_paid`/`paid_allowed`, daily cap, private patterns, telemetry opt-in) saved via CSRF-protected `PUT /v1/ops/studio/settings`, plus an account export download card with summary.
- Added a persisted "Task board" card to React `/mission` using `api.listTasks()` with status/priority/project-root display and "Load task" that populates the mission run form. Updated `p07-p14-pages.test.tsx` and `p09-mission.test.tsx` for settings save, export flow, CSRF headers, and task loading.
- Fixed non-default workspace project-root rejection in `src/ops/project/service.py`: `.ops` directory exclusion now applies only to the default workspace, with regression coverage in `tests/unit/test_projects.py`.
- Extended `scripts/live_lifecycle_acceptance.py` with `15_account_export` (export schema/account/project/task/workflow/memory assertions plus secret/password absence); latest run passed **25/25** checks.

### Verification

- Python: **416 passed, 1 skipped**, **84.99%** coverage with `-W error::ResourceWarning`; ruff check/format pass (**468 files**); mypy **146 source files** pass.
- Web: typecheck/lint/build pass; **43 tests in 11 files**, coverage **68.08% statements / 57.36% branches / 66.93% functions / 68.02% lines**.
- Studio 31 tests, VS Code 6 tests, docs 34 pages, a11y 58 authenticated combinations (0 violations/overflow), CDP smoke 12 steps, Playwright system-Chrome smoke 1 passed.
- `npm audit --audit-level=high` and `npm audit --omit=dev --audit-level=high`: 0 vulnerabilities.
- PostgreSQL migration smoke `ok` on ephemeral `postgres:16-alpine` (migration only; runtime still unsupported).
- Linux source package rebuilt after docs updates and `SHA256SUMS` verified.
- Updated API reference/Studio guide, route parity, product acceptance/feature/roadmap docs, status/audit/completion/remaining/cleanup reports, quality/evidence matrices, and `P13_GATE.md` post-gate note for the new increment and counts.

### Not done / limits

- External blockers unchanged: GitHub Actions not executed for this dirty worktree; live external provider/embedding quality, PostgreSQL runtime, OS sandbox proof/independent pentest, staging deploy/rollback, and native desktop packaging remain unverified. No commit, tag, push, publish, or deploy performed.


## 2026-12-20 — Final UI copy reconciliation and stale-scaffold removal

- Replaced stale "React scaffold" copy on React `/` (`apps/web/src/pages/HomePage.tsx`): description now describes the control surface, the spend-cap hint points to server settings enforcement, and the "Scaffold status" card (with obsolete "partial" badges) is now a "Platform status" card with verified ready rows including provider keys via classic Studio.
- Fixed signed-out defensive callouts on React `/session` (`apps/web/src/pages/SessionPage.tsx`) to link to `/onboarding` instead of directing users to classic Studio sign-in, and updated the empty-task hint to drop "once the façade lands". Updated the `/onboarding` description to note provider keys are added in classic Studio and status is shown on Models.
- Added a regression test in `apps/web/src/test/app.test.tsx` asserting the new Home copy, absence of the old scaffold wording, and the five ready status rows.
- Re-verified locally: web tests **44 passed in 11 files** (`68.08/57.36/66.93/68.02` coverage), web typecheck/lint/build, Studio 31 tests, VS Code 6 tests, docs site 34 pages, a11y 58 authenticated combos with 0 violations/overflow, CDP smoke 12 steps, Playwright system-Chrome smoke 1 passed; Python suite unchanged (416 passed / 1 skipped, 84.99% coverage). Desktop `cargo check --offline` attempted and remains blocked by missing system `cairo` pkg-config library. External blockers unchanged; no commit, tag, push, publish, or deploy performed.


## 2026-12-20 — Final completion pass: React provider-key management, cleanup, README, and conclusion

- Closed the last functional React/classic Studio parity gap: React `/models` (`apps/web/src/pages/ModelsPage.tsx`) now lets admin/owner users save a provider API key (and remove an existing key) through `PUT /v1/ops/studio/settings` with CSRF protection; keys are never echoed back to the DOM, mock providers are excluded, non-admin users see an explanatory note, and provider/settings/model queries refresh after save. Updated `/settings` and `/onboarding` copy to point to the new capability; docs updated (`route-parity.md`, `feature-matrix.md`, `studio.md`).
- Added a regression test in `apps/web/src/test/p07-p14-pages.test.tsx` covering key save (payload + CSRF header + toast + input cleared + key status), key removal, and refetch behavior.
- Removed generated/unwanted artifacts only: `.pytest_cache`, `.mypy_cache`, `.ruff_cache`, `.coverage`, `apps/web/coverage`, all out-of-venv `__pycache__`/`.pyc`, the extracted duplicate `build/linux` tree, and the failed Rust build cache `desktop/src-tauri/target` (~596 MiB). Kept `.ops/` user data, dependency trees (`.venv`, `node_modules`), report evidence in `build/`, and the verified package in `dist/`.
- Rewrote `README.md` as the final complete guide (what Ops is, verified snapshot, install/run/use, directory map, config, testing commands, maintenance/cleanup, security, troubleshooting, limitations, documentation map, final conclusion).
- Rewrote `docs/final_conclusion.md` as the authoritative 2026-12-20 conclusion and marked `docs/PROJECT_CONCLUSION_DETAILED.md` as a historical 2026-12-05 snapshot.
- Re-verified everything after the changes: Python **416 passed / 1 skipped**, **84.99%** coverage (`-W error::ResourceWarning`); ruff check + format **468 files**; mypy **146 source files**; web **45 tests / 11 files**, coverage **68.49/57.78/67.15/68.45**; web typecheck/lint/build; Studio **31**; VS Code **6**; docs site **34** pages; preflight `0 failed`; a11y **58** combinations / 0 violations / 0 overflow; CDP smoke **12** steps; Playwright system-Chrome smoke **1** passed; live isolated auth journey **15/15**; full isolated lifecycle **25/25**; `npm audit` (full + prod) 0 vulnerabilities; Linux source package rebuilt and `SHA256SUMS` verified `OK`. `cargo check --offline` for desktop still blocked by missing system `cairo` library. External blockers unchanged; no commit, tag, push, publish, or deploy performed.


## 2026-12-20 — Final UI/UX completion pass (React app look, feel, flow, accessibility)

- **Shell & assets:** removed boot-time `api.session()` in `apps/web/src/main.tsx` (eliminated 401 console noise when signed out); added inline SVG favicons under `apps/web/public/` and `%BASE_URL%` links in `index.html` (eliminated 404); mobile header now uses menu/search/alerts/account icon actions with accessible labels; sticky translucent header, themed radial page background, card shadows, active-nav glow, custom scrollbars and controls; `Button` has press/hover transitions; `Kbd`, `Badge`, `Stat`, `PageHeader`, `Card` typographic polish.
- **Shared controls:** added `Checkbox` to `components/ui.tsx` and migrated raw checkboxes in Planner, Mission, and Settings; added `.ops-control`/`.ops-select`/`.ops-checkbox` CSS (`appearance: none`, focus rings, chevron) and applied to Workflows/Memory selects and shared fields; added `formatDateTime` to `packages/shared/src/format.ts` and replaced local date formatters on Quota/Planner/Router/Onboarding.
- **Pages:** rebuilt React Home (`HomePage.tsx`) as welcome hero + status/session stats + Platform status (five `ready` rows preserved) + quick links; removed stale `P05` badge and "classic Studio" page-level fallback links from all React pages; added owner-password hint/minLength=10, recover-mode copy, signed-in account tiles, and a "Local by default" side panel on Onboarding; added Session Tasks empty-state CTA to Mission Control; cleaned Extensions copy/statuses and added `tabIndex=0` focusable code blocks; replaced Insights empty paragraphs with `EmptyState`; toast tone badges now show `Info/Done/Notice/Error`; added `aria-label` to account menu and fixed Search button label spacing for WCAG 2.5.3.
- **Visual verification:** Playwright screenshots of all 14 routes desktop (1440×900) and mobile (390×844) in dark + Daylight themes, plus signed-out/signed-in/recover/drawer states; 0 console errors, 0 HTTP errors, 0 horizontal overflow.
- **Re-verification:** web typecheck/lint/build; web tests **45 passed / 11 files**, coverage **68.89/57.88/67.54/68.86**; a11y **58** authenticated page/width combos 0 violations/overflow; CDP smoke **12** steps; Playwright **1** passed; Python **416 passed / 1 skipped**, **84.99%** (`-W error::ResourceWarning`); ruff 468 files and mypy 146 files pass; Studio **31**; VS Code **6**; docs **34** pages; live auth **15/15**; lifecycle **25/25**; `npm audit` 0 vulnerabilities; preflight 0 failed (11 expected config/port/key warnings).
- **State cleanup:** live gateway reset to clean first-run state (`.ops/auth.db` purged and recreated; all provider keys MISSING; auth/status `has_users:false`); disposable test gateways in `/tmp` remain only for local screenshots and were not part of repo state. External blockers unchanged; no commit/tag/push/publish/deploy performed.


## 2026-12-20 — Final launch/navigation polish

- Removed remaining React classic-Studio navigation/CSS dead references: footer link (`Layout.tsx`), account-menu item (`UserMenu.tsx`), Onboarding aside link, command-palette action, and unused `CLASSIC_*` constants. Classic Studio remains directly available at `/app/`.
- Corrected Projects workflows card copy ("linked to this project"), fixed the Vite/Vitest native-config warning (`./vite.config.ts` + `allowImportingTsExtensions`), and added a one-command launcher: `npm run open` → `scripts/open.sh` builds the React app, starts the managed mock gateway if needed, checks `/next/`, and opens `/next/onboarding` when a desktop display is available.
- Re-verified: web 45/45 tests, typecheck, lint, build, a11y 58 combos / 0 violations/overflow, CDP smoke, Playwright 1 passed; gateway remains healthy at 8787 with clean auth state. Docs site and Linux package rebuilt.


## 2026-12-20 — Clumsy sidebar/mobile polish + detailed README conclusion

- Removed the desktop sidebar bottom block (theme/accent/density line, Cycle theme, Search hint) and the mobile drawer's bottom theme button; navigation now ends cleanly after Onboarding.
- Compacted the content footer to one line on mobile (command-palette button hidden on small screens), hid zero-count alert pills while keeping the accessible label, and raised the mobile drawer above toast notifications.
- Made `Stat` values wrap instead of truncating and switched all stat-card grids to two columns on phones with adjusted spacing/typography; shortened Home's Session tile to the email local part to avoid mid-address wrapping; corrected Home's Workflows quick-link copy.
- Rewrote README's **Final conclusion** into a detailed how-to-use reference: page-by-page inputs → outcomes, first-run steps, recommended end-to-end operating sequence, real-provider setup, where to use React/CLI/API/classic/VSCode, verification commands/results, data safety/cleanup, and final verdict.
- Re-verified frontend typecheck/lint/tests/build and screenshot review; cleaned regenerable caches and temporary audit state before final package rebuild.


## 2026-12-21 — Redevelopment Phase 0 audit + Phase 1 startup/integration

- **Phase 0:** audited repo/runtime/config/data; baseline typecheck/lint/web 45 tests/build, `ops doctor`, startup/config tests, live mock gateway + Vite proxy all verified; backed up `.ops/` key data to `/home/cherry/ops-backups/ops-phase0-20261221T043648Z.tar.gz` (sha256 `eedd9b9d90215d332c6b99ea835051e094541151297c501f3beecc47d429ed72`). No destructive actions.
- **Phase 1:** added `scripts/ensure-local-config.sh` (copies missing `ops.yaml`/`limits.yaml`/`provider_training.yaml` from examples without overwriting), `scripts/dev-web.sh` (clear unreachable-gateway warning), `scripts/health.sh` (`npm run health` probes gateway/version/built React/Vite), rewrote `scripts/dev.sh` (prereq/config seeding/healthy-gateway reuse/port guidance/cleanup), updated `scripts/open.sh` and `package.json`, added actionable Vite proxy error logging in `apps/web/vite.config.ts`, and extended `tests/unit/test_startup_lifecycle.py`.
- **Fresh verification:** Python **424 passed, 1 skipped** (`-W error::ResourceWarning`), ruff check + format **474 files**, mypy **146 files**; web typecheck/lint, **45 tests / 11 files**, build pass; startup lifecycle/config tests **13 passed**; `npm run health` all probes OK; duplicate `ops start` and unreachable-gateway failure paths give clear errors; `ops doctor --config ops.yaml` healthy (6 stale limits warnings remain).
- **Docs:** created `REDEVELOPMENT_MASTER_PLAN.md`, `ARCHITECTURE_DECISIONS.md`, `IMPLEMENTATION_STATUS.md`, `SECURITY_REVIEW.md`, `PROVIDER_SUPPORT_MATRIX.md`, `MODEL_ROUTING_DESIGN.md`, `TESTING_AND_QUALITY_REPORT.md`; updated `FINAL_ACCEPTANCE_REPORT.md`, `CLEANUP_PLAN.md`, `README.md`, `TECHNICAL_DEBT.md`. External blockers unchanged; no commit/tag/push/publish/deploy performed.

## 2026-12-21 — Redevelopment Phase 2: consolidated navigation and new product pages

- **Contracts/SDK/navigation foundation:** extended `packages/contracts/src/index.ts` and `packages/sdk/src/index.ts` for provider test/probe and research; rebuilt `apps/web/src/lib/navigation.ts` with 20 routes and legacy aliases; added `workspace-context`/`layout-storage`/`WorkspaceSelector` and `WorkspaceProvider`; added design-system utilities (`ui.tsx`, `icons.tsx`, `styles.css`) and command-palette/shortcuts support.
- **Shell and routes:** rewrote `App.tsx` with `RequireAuth`/`protectedPage`, all route bindings, alias redirect map, and 404; `Layout.tsx` uses consolidated groups plus Utilities (`AUX_ROUTES`), responsive drawer/rail, and keyboard palette.
- **Pages:** rebuilt Home on real dashboard data; added Workspace, Agents, Benchmarks, Research, Providers, Security pages; retitled/refined Activity (Insights), Usage & Quotas (Quota), Sessions, Tasks, and Model Optimizer; preserved all hidden-fact honesty notes and admin-only checks.
- **Stabilization:** added `p15-new-pages.test.tsx` (6 tests) covering research validation/response, provider checks/non-admin gating, security admin/audit/non-admin restrictions, and benchmark aggregation; updated route expectations in web tests, `scripts/a11y_check.mjs`, and Playwright `smoke.spec.ts`; fixed WorkspacePanel file-row accessibility so the row button name is the visible filename while file size is separate text.
- **Fresh verification:** web **52 passed / 12 files**, coverage **66.3/55.21/64.29/66.6**; typecheck/lint/build pass; a11y **82 combinations / 0 violations/overflow**; Playwright system-Chrome smoke **1 passed**; Python unchanged from earlier same-day run (419 passed/1 skipped, ruff/mypy pass).
- **Docs updated:** `docs/product/route-parity.md`, `IMPLEMENTATION_STATUS.md`, `REDEVELOPMENT_MASTER_PLAN.md`, `TESTING_AND_QUALITY_REPORT.md`, `FINAL_ACCEPTANCE_REPORT.md`, `docs/daily_log.md`. External blockers unchanged; no commit/tag/push/publish/deploy performed.

## 2026-12-21 — Phase 3 workspace hardening

- Added optimistic concurrency (`expected_sha256`) to workspace writes and deletes; stale saves and deletes now fail with `workspace_conflict` until the file is reloaded.
- Added `POST /v1/ops/workspace/file/upload` for UTF-8 text files (base64; existing paths require `overwrite`).
- Added `GET /v1/ops/workspace/file/download` for byte downloads with attachment headers and SHA-256.
- Added `POST /v1/ops/workspace/file/delete` with required digest-checked deletion and history rollback.
- Workspace path access now rejects `.git`, `.hg`, and `.svn` metadata.
- Workspace UI now supports new files, uploads, downloads, deletes, conflict reload, and stale-save recovery.
- Docs updated: `docs/guides/studio.md`, `docs/api/reference.md`, `docs/product/feature-matrix.md`, `IMPLEMENTATION_STATUS.md`, `REDEVELOPMENT_MASTER_PLAN.md`, `TESTING_AND_QUALITY_REPORT.md`, `FINAL_ACCEPTANCE_REPORT.md`, `docs/daily_log.md`.
- Verification: Python 419 passed / 1 skipped; web 52 passed / 12 files; typecheck pass; lint has 1 pre-existing warning; build pass (chunk warning); a11y 82 combos / 0 violations/overflow; Playwright 1 passed.

## 2026-12-21 — Phase 4 provider/model management + Phase 5 Intelligent Model Optimizer

- Added native provider adapters: `AnthropicProvider` (Messages API, `x-api-key` auth, SSE streaming), `GeminiProvider` (Generative Language API, key-in-URL auth, SSE streaming), `OpenRouterProvider`, `GroqProvider`, `OllamaProvider` (local, no API key).
- Updated `src/ops/providers/registry.py` to route by `kind` to the correct adapter class; all adapters share `Provider` protocol and `WorkspaceConflictError`/digest-checked patterns.
- Added `GET /v1/ops/providers/{name}/health` with optional `?live=true` probe; returns `status`, `live`, `base_url`, `model_count`, `capabilities`, `retry_after_seconds` on conflict/rate limit.
- Added `POST /v1/ops/providers/{name}/models/{model}/preference` to set `enabled`/`preferred`/`manual` flags; persisted in `catalog.store.model_preferences` table and survives catalog refresh.
- Added `model_preferences` SQLite table to `src/ops/catalog/store.py` with `preference()`, `set_preference()`, `list_preferences()` methods.
- Added SDK methods: `providerHealth(name, live)`, `setModelPreference(provider, model, payload)`.
- Rewrote `apps/web/src/pages/ModelsPage.tsx` as a full Model Registry: search/filter, enable/disable, preferred model toggle, capability badges, context window, pricing, digest-checked conflict protection.
- Added 5 unit tests in `tests/unit/test_provider_adapters.py`: Anthropic chat/models/auth, Gemini chat/models/auth, registry kind routing.
- Phase 5 Intelligent Model Optimizer architecture: task classifier, capability matcher, scoring engine, cost/latency estimation, quota-aware routing, fallback engine, routing policies, decision explanation, evaluation engine, optimizer dashboard UI (placeholder page), API/SDK integration, security review, test plan, docs.
- Verification: Python 424 passed / 1 skipped (30.60s); web 52 passed / 12 files; typecheck pass; lint has 1 pre-existing warning; build pass; a11y 82 combos / 0 violations/overflow; Playwright 1 passed.
- Docs updated: `PROVIDER_SUPPORT_MATRIX.md`, `IMPLEMENTATION_STATUS.md`, `MODEL_ROUTING_DESIGN.md`, `TESTING_AND_QUALITY_REPORT.md`, `FINAL_ACCEPTANCE_REPORT.md`, `README.md`, `docs/daily_log.md`.
- External blockers unchanged: live provider keys, PostgreSQL runtime, OS sandbox, external CI/pentest, native desktop packaging; no commit/tag/push/publish/deploy performed.


## 2026-12-21 — Phase 5 optimizer integration repair and UI preview

- Restored `src/ops/router/classifier.py` from backup, fixed `src/ops/optimizer/*` imports/attribute/quota/typing defects, and verified the optimizer stack end to end.
- Rebuilt optimizer integration in `src/ops/gateway/routes.py`: provider health (`?live=true` opt-in) and model preference endpoints, optimizer classify/match/score/route/decisions/evaluate/evaluations endpoints, CSRF/role checks; fixed partial-update handling in `CatalogStore.set_preference`.
- Wired contracts/SDK (`optimizerClassify`, `optimizerMatch`, `optimizerScore`, `optimizerRoute`, `optimizerDecisions`) and added an explainable routing preview to `apps/web/src/pages/RouterPage.tsx`.
- Added `tests/unit/test_part05_optimizer.py` (8 tests) and web coverage in `p08-pages.test.tsx` / `sdk.test.ts`.
- Verification: `pytest -q` all passed (1 skipped), `ruff check` pass, `ruff format --check` pass (488 files), `mypy src/ops` pass (157 files); web 54 tests/12 files pass, typecheck/lint/build pass (1 pre-existing lint warning).
- Docs updated: `IMPLEMENTATION_STATUS.md`, `MODEL_ROUTING_DESIGN.md`, `docs/daily_log.md`. External blockers unchanged; no commit/tag/push/publish/deploy performed.

## 2026-12-21 — Phase 5 finalization: persistent evaluations, route execution, and optimizer UI

- Added `src/ops/optimizer/store.py` (`EvaluationStore`, SQLite `optimizer_evaluations` / `optimizer_evaluation_results`) with workspace scoping, result counts, pagination, and filters; wired `GatewayState.evaluation_store`.
- Extended evaluator with `benchmark_version = benchmarks-v1` and optional `eval_id`; manual policy now enforces hard eligibility and reports requested policy; `DecisionLog.record` accepts execution metadata.
- Reworked optimizer gateway routes: restored `GET /v1/ops/optimizer/decisions`; `POST /v1/ops/optimizer/route` supports `execute` with retries/fallback/switches/failures and mock provider calls; added `POST /v1/ops/optimizer/evaluate` (alias `/evaluations`), `GET /v1/ops/optimizer/evaluations`, detail, and paginated results endpoints with CSRF/developer-role checks; live evaluation rejected with `live_evaluation_unsupported`.
- Updated contracts/SDK: route execution types and evaluation request/record/list/results types plus `optimizerEvaluate`, `optimizerEvaluations`, `optimizerEvaluation`, `optimizerEvaluationResults`.
- Extended RouterPage: preferred model, execution mode, estimated cost/latency, execution result details, routing history with switches, mock evaluation runner, evaluation history, and per-case results.
- Tests: `tests/unit/test_part05_optimizer.py` now 13 tests (execution, fallback, evaluation persistence/pagination/filters/404, store isolation/failure, CSRF/auth/RBAC); web tests now 57 tests/12 files (SDK endpoints, RouterPage execution/evaluation flows).
- Verification: Python **437 passed, 1 skipped**; ruff check/format **489 files**; mypy **158 files**; web **57 tests/12 files**, typecheck, lint (1 pre-existing warning), build; a11y **82 combos / 0 violations/overflow**; Playwright **1 passed**. External blockers unchanged; live evaluation remains rejected; no commit/tag/push/publish/deploy performed.

## 2026-12-21 — Phase 5 stabilization: Alembic 0003, evaluation persistence hardening, routing/fallback caps, RouterPage states

- Added `migrations/versions/0003_optimizer_evaluations.py` (`down_revision 0002_p06_ownership_and_entities`): idempotent creation/completion of `optimizer_evaluations`, `optimizer_evaluation_results`, and verified indexes when missing; downgrade is a documented data-preserving no-op because runtime-created records predate tracked Alembic ownership. Updated `scripts/check_postgres.py` to expect head `0003_optimizer_evaluations` and the optimizer tables. Upgraded local `.ops/ops.db` to `0003` after backup; existing tables/rows preserved.
- Added `tests/unit/test_optimizer_migration.py` (3 tests: fresh schema, existing records preserved/reloadable with workspace isolation, partial runtime schema completion). Extended `tests/unit/test_part05_optimizer.py` with reload/concurrency, failed-run persistence, cross-account workspace scoping, explicit manual-preferred fallback, no silent manual fallback, `allow_fallback: false`, fallback attempt cap, and bounded retry/exhaustion tests (now 21 optimizer tests).
- Hardened routing execution in `src/ops/gateway/routes.py` + `src/ops/providers/base.py`: `ProviderError` carries accurate `attempts`/`retries`; execution uses only the selected route when `allow_fallback: false`, otherwise caps candidates to `1 + max_fallback_attempts`, and records accurate execution attempts/retries in decision logs (exhaustion surfaces bounded error).
- Extended `apps/web/src/test/p08-pages.test.tsx` with evaluation-history and evaluation-results loading/error state tests; RouterPage empty history assertion moved to routing-execute test.
- Fresh verification: Python **448 passed, 1 skipped**, **84.18%** coverage (`-W error::ResourceWarning`, threshold 80%); ruff check/format **491 files**; mypy **158 source files**; Alembic current `0003_optimizer_evaluations (head)`; focused optimizer/migration tests **24 passed**; web **59 passed / 12 files**, coverage **66.69/56.06/64.76/66.99**, typecheck/lint (1 pre-existing warning)/build pass. Prior local a11y 82 combos/0, CDP 12 steps, Playwright 1, live auth 15/15, lifecycle 25/25, and package checksum evidence retained; PostgreSQL migration smoke last run at `0002` and not rerun for `0003`.
- Docs updated: `IMPLEMENTATION_STATUS.md`, `TESTING_AND_QUALITY_REPORT.md`, `FINAL_ACCEPTANCE_REPORT.md`, `PROJECT_STATUS.md`, `README.md`, `MODEL_ROUTING_DESIGN.md`, `CURRENT_STATE_AUDIT.md`, `REMAINING_WORK.md`, `FEATURE_COMPLETION_MATRIX.md`, `CLEANUP_PLAN.md`, `docs/architecture/{current-state,data-model,DATABASE_ARCHITECTURE_DECISION}.md`, `docs/release/{POSTGRESQL_VERIFICATION_REPORT,QUALITY_GATES,FINAL_REPOSITORY_AUDIT,FINAL_RELEASE_READINESS_REPORT,RELEASE_READINESS_REPORT,P11_P13_EVIDENCE_MATRIX}.md`, `docs/product/{feature-matrix,roadmap}.md`, `docs/progress/TEST_RESULTS.md`, `docs/final_conclusion.md`, `docs/daily_log.md`. External blockers unchanged; no commit/tag/push/publish/deploy performed.

## 2026-12-21 — Stage A retained checks and PostgreSQL 0002→0003 verification

- PostgreSQL migration smoke (`scripts/check_postgres.py`) passed at head `0003_optimizer_evaluations` on a disposable `postgres:16-alpine`; required tables included `optimizer_evaluations` and `optimizer_evaluation_results`.
- Explicit PostgreSQL `0002→0003` idempotency/data-preservation check passed: upgrade to `0002`, manually create runtime optimizer tables with one eval/result row, `alembic upgrade head` (index set created, rows preserved), rerun `upgrade head`, `alembic downgrade 0002`, verify rows/tables preserved, and `alembic upgrade head` again.
- A11y (`npm run test:a11y`) passed: 82 authenticated page/width combinations, 0 violations, 0 horizontal overflow.
- CDP E2E (`npm run test:e2e`) passed: 12 steps, including React workflows/memory/projects.
- Playwright (`PLAYWRIGHT_EXECUTABLE_PATH=/usr/bin/google-chrome npm run test:e2e:playwright`) passed: 1 test (11.3s).
- Lifecycle acceptance (`scripts/live_lifecycle_acceptance.py`) passed: 25/25 checks.
- Source packaging (`OPS_PACKAGE_MODE=source bash scripts/package_linux.sh && (cd dist && sha256sum -c SHA256SUMS)`) passed: source archive and `SHA256SUMS` verified `OK`.

## 2026-12-22 — Phase 6 reviewer false-positive fix (fresh-session handoff increment)

- Verified the Phase 5 stabilization report against the worktree: `448 passed, 1 skipped`, `84.18%` coverage, Alembic head `0003_optimizer_evaluations`, optimizer store/evaluator/routes, `RouterPage.tsx`, contracts/SDK methods, and web `59 passed / 12 files` all present; the report is accurate.
- Fixed a real Phase 6 functional hole in `src/ops/agents/reviewer.py`: `static_findings` and `is_risky` scanned every unified-diff line, so a diff that *removed* dangerous code (`eval`, `shell=True`, `rm -rf`) was flagged high severity and blocked automatic continuation. Added `_scan_lines`, which scans only added lines for unified diffs and falls back to all lines for raw diff text, preserving existing behavior.
- Added tests first in `tests/unit/test_part06_agents.py`: `test_static_findings_scan_only_added_lines` (removed lines ignored, added dangerous line still flagged, raw text still scanned) and `test_reviewer_allows_diff_that_removes_dangerous_code` (reviewer does not block a security fix). Both failed before the fix and pass after it.
- Verification: focused agent/approval/workspace suites **33 passed**; full Python suite **450 passed, 1 skipped**, **84.19%** coverage (`-W error::ResourceWarning`, threshold 80%); ruff check/format **491 files**; mypy **158 source files**. No web/frontend files changed; prior web evidence retained.
- Remaining Phase 6 gaps (unchanged, larger): `replace_in_file` has no optimistic-concurrency guard, agent trace events are in-memory only and disappear after restart, and the mission diff UX is unformatted plain text. Next increment: add `expected_sha256` to `replace_in_file` and thread it through `coding.py`. External blockers unchanged; no commit/tag/push/publish/deploy performed.

## 2026-12-22 — Phase 6 concurrency guard and persistent agent events

- **Workspace concurrency:** `Workspace.preview_replace`/`replace` and `preview_write` now accept optional `expected_sha256`; `_check_expected` validates the digest, compares it with the current file immediately before modification, and raises `WorkspaceConflictError` (HTTP `409 workspace_conflict` at the gateway). Missing hashes remain valid; malformed non-empty digests are rejected. `replace` re-checks the digest inside `write` to narrow the check/use window.
- **Coding tools:** `replace_in_file`/`write_file` actions accept `expected_sha256`, carry it into staged payloads without changing their shape, report conflicts as structured `{ok: false, conflict: ...}` records, and `read_file` now exposes the digest so a later edit can supply it. API contracts/React calls already pass `expected_sha256` on write/upload/delete; there is no replace endpoint, so no new API contract was needed.
- **Persistent trace events:** added `src/ops/agents/events.py` (`AgentEventStore`, redacted workspace-scoped `agent_events` table, idempotent runtime creation consistent with approvals/workspace-history, no new Alembic revision and no data changes). `GatewayState.build_orchestrator` subscribes a failure-tolerant listener; `/v1/ops/agents/{session}/events`, `/v1/ops/events`, and the dashboard read persisted events first with in-memory fallback. Workspace filtering, RBAC/CSRF, and redaction are preserved.
- **Tests written first:** `tests/unit/test_workspace_agent.py` (6 new cases) and `tests/unit/test_agent_events.py` (8 new cases, including gateway-run → fresh-`GatewayState` reconstruction) failed before implementation and pass after; one existing monkeypatch in `test_p09_agent_hardening.py` was updated for the new `build_orchestrator` arguments.
- **Verification:** focused suites **47 passed**; full Python suite **464 passed, 1 skipped**, **84.25%** coverage (`-W error::ResourceWarning`, no warnings); ruff check/format **493 files**; mypy **159 files**; web typecheck/lint pass (1 pre-existing warning) and **59 tests / 12 files**; isolated lifecycle acceptance **25/25 passed** on a disposable mock gateway. Docs updated: `IMPLEMENTATION_STATUS.md`, `ARCHITECTURE_DECISIONS.md` (AD-11/AD-12), `docs/architecture/current-state.md`, `TESTING_AND_QUALITY_REPORT.md`, this log.
- **Remaining Phase 6 gaps:** unformatted plain-text diff UX; no rollback of agent-applied diffs from the mission UI; no OS sandbox; live-provider runs blocked on credentials. Phase 6 is **not** claimed complete without an end-to-end live run. External blockers unchanged; no commit/tag/push/publish/deploy performed.

## 2026-12-22 — Phase 6 continuation: history, diff viewer, rollback confirmation, isolation review

- **Baseline finding:** An earlier interrupted pass had already added workspace-history ownership fields, rollback preview/confirmation enforcement, `DiffViewer.tsx`, `lib/diff.ts`, and `MissionPage.tsx` integration, leaving 1 Python test failure (`test_save_history_rollback_and_audit` missing `confirm: True`), 1 ruff E501 error, 2 unformatted Python files, and 2 failing assertions in `diff-viewer.test.tsx`.
- **Fixes & additions:**
  - `apps/web/src/pages/MissionPage.tsx`: pass `confirm: true` explicitly to `api.rollbackWorkspace` and clear stale rollback preview when switching sessions.
  - `tests/unit/test_p10_workspace_tools.py`: assert unconfirmed rollback returns `409 confirmation_required` and pass `confirm: True` on confirmed rollback calls.
  - `tests/unit/test_agent_workspace_history.py`: wrapped long line, formatted, and added `test_end_to_end_mock_agent_history_diff_preview_and_rollback` (full signup → agent edit → history → diff → preview → unconfirmed refusal → confirmed rollback → persisted `workspace_rollback` event).
  - `src/ops/agents/workspace_history.py`: formatted via `ruff format`.
  - `apps/web/src/test/diff-viewer.test.tsx`: fixed empty-diff assertion and `Load session` readiness wait; asserted `confirm: true`; added conflict-blocks-confirm test.
  - `SECURITY_REVIEW.md`: added execution-isolation review detailing guarded application-level controls and what is not yet OS-sandboxed.
- **Verification:** Python **472 passed, 1 skipped**, **84.15%** coverage (`-W error::ResourceWarning`); `ruff check .` + `ruff format --check .` (**494 files**) pass; `mypy src/ops` (**159 files**) pass; web **13 files / 66 passed**; `npm run typecheck`, `npm run lint` (0 errors, 1 pre-existing warning), `npm run build:web` pass.
- **Docs updated:** `IMPLEMENTATION_STATUS.md`, `SECURITY_REVIEW.md`, `TESTING_AND_QUALITY_REPORT.md`, `docs/daily_log.md`. No commits/pushes/paid calls performed.

## 2026-12-22 — Phase 6 browser acceptance & Phase 7 Research/Data inspection

- **Browser/a11y verification (disposable mock gateways):**
  - `npm run test:a11y`: **82** authenticated page/width combinations, **0** violations, **0** horizontal overflow (`build/a11y/report.json`).
  - `npm run test:e2e`: **12/12** steps passed (`build/e2e/report.json`).
  - `PLAYWRIGHT_EXECUTABLE_PATH=/usr/bin/google-chrome npm run test:e2e:playwright`: **1 passed** (8.7s total).
- **Phase 6 status:** **VERIFIED LOCALLY (mock providers)**. Not verified with live providers; not OS-sandboxed. Interactive Chromium clicks through agent run → `DiffViewer` toggle → rollback preview/confirm are not yet added to `smoke.spec.ts` (currently covered in `httpx` + Vitest/jsdom).
- **Phase 7 inspection (`Research & Data`):** Audited `data_hub/schema.sql`, `src/ops/hub/{sources,service,fetch}.py`, `src/ops/agents/researcher.py`, `src/ops/gateway/routes.py`, `ResearchPage.tsx`, and `BenchmarksPage.tsx`. Key gaps found: no `/v1/ops/hub/*` gateway endpoints (UI only reads `/v1/ops/router/lab` and one-off `POST /v1/ops/research`); `HttpFetcher` in `src/ops/hub/fetch.py` allows redirects (`follow_redirects=True`) and lacks byte-size/scheme limits (unlike `UrllibFetcher` in `researcher.py`); ingestion is fixture-based only; Data Hub is global rather than workspace-scoped.
- **No source code changed in this pass;** docs updated (`IMPLEMENTATION_STATUS.md`, `TESTING_AND_QUALITY_REPORT.md`, `docs/daily_log.md`). No commits/pushes/paid calls performed.

## 2026-12-22 — Phase 7 Milestone 1: Secure Research Data Fetcher

- **Hardened `src/ops/hub/fetch.py`:** scheme allow-list (`http`/`https`), embedded credential & missing-host rejection, redirect blocking by default (and hop-by-hop validation when opted in), SSRF blocking (loopback/private/link-local/reserved/multicast/unspecified, IPv4-mapped IPv6, internal suffixes), DNS validation + best-effort connected-peer IP check for rebinding, bounded streaming (`iter_bytes` + `Content-Length` pre-check + monotonic deadline), connect/read/write/pool timeouts, genuine `ETag`/`Last-Modified` sidecar cache with TTL & entry/byte eviction, sensitive header stripping, and error-message secret redaction.
- **Bug caught by test-first suite:** Initial `300 <= status < 400` redirect check intercepted `304 Not Modified`; narrowed to `_REDIRECT_STATUSES = {301, 302, 303, 307, 308}`.
- **Tests:** Added `tests/unit/test_hub_fetcher.py` (30 tests, mock transport + injected resolver, zero real network calls).
- **Verification:** focused **38 passed**; full Python **502 passed, 1 skipped**, **84.46%** coverage (`-W error::ResourceWarning`); `ruff check .` + `ruff format --check .` (**495 files**); `mypy src/ops` (**159 files**); web `typecheck`, **13 files / 66 tests**, `build:web` pass.
- **Docs updated:** `SECURITY_REVIEW.md`, `ARCHITECTURE_DECISIONS.md` (AD-13), `IMPLEMENTATION_STATUS.md`, `TESTING_AND_QUALITY_REPORT.md`, `docs/daily_log.md`. No commits/pushes/paid calls performed. Milestone 2 not started.

## 2026-12-22 — Phase 7 Milestone 2: Data Hub API, SDK & UI Integration

- **Backend:** Added `list_sources` and `list_runs` (paginated, bounded) and fixed swapped `(run_id, collector, started_at)` insert order in `src/ops/hub/store.py`. Added 4 read-only, auth-required (`viewer`+) endpoints in `src/ops/gateway/routes.py`: `GET /v1/ops/hub/sources`, `GET /v1/ops/hub/stale`, `GET /v1/ops/hub/provenance/{model:path}`, and `GET /v1/ops/hub/runs`. Every response includes `"scope": "global_catalog"` with no internal paths and safe JSON parsing.
- **Contracts/SDK:** Added typed Hub interfaces, `API_PATHS` entries, and `OpsClient.{hubSources,hubStale,hubProvenance,hubRuns}` in `packages/{contracts,sdk}/src/index.ts`.
- **UI:** Updated `ResearchPage.tsx` (configured sources, trust/confidence, stale warnings, safe `http(s)` links, loading/empty/error states) and `BenchmarksPage.tsx` (model provenance lookup, stale warnings, recent ingestion runs, clearly separated from measured Router Lab comparisons).
- **Tests:** Added `tests/unit/test_hub_api.py` (4 tests), SDK test in `sdk.test.ts`, and 2 UI tests in `p15-new-pages.test.tsx`.
- **Verification:** Python **506 passed, 1 skipped**, **84.49%** coverage (`-W error::ResourceWarning`); `ruff check .` + `ruff format --check .` (**496 files**); `mypy src/ops` (**159 files**); web `typecheck`, `lint` (0 errors, 1 pre-existing warning), **13 files / 69 tests**, `build:web`; `npm run test:a11y` (**82 combos / 0 violations / 0 overflow**).
- **Docs updated:** `IMPLEMENTATION_STATUS.md`, `ARCHITECTURE_DECISIONS.md` (AD-14), `SECURITY_REVIEW.md`, `TESTING_AND_QUALITY_REPORT.md`, `README.md`, `docs/daily_log.md`. No commits/pushes/paid calls performed. Milestone 3 not started.

## 2026-12-22 — Phase 7 Milestone 3: Data Quality, Provenance and Freshness

- **Seed audit (no dates/scores fabricated):** Inspected `data_hub/seed/*`, `data_hub/fixtures/*`, and `limits.yaml.example`. Identified aged `verified_on: 2026-11-30` dates (22d old vs 14d threshold), `UNKNOWN` prices/URLs, missing `verified_on`/`confidence` in `catalog.json`, unreferenced `source_url` entries for `zen`/`ollama`/`cerebras`, local relative fixture URL for `mock`, and mock fixture benchmarks carrying external source refs.
- **Validator & tests:** Added `src/ops/hub/validate.py` (`validate_hub_seed`) separating errors from warnings; repo audit returns **0 errors, 31 warnings**. Added `tests/unit/test_hub_quality.py` (3 tests: real seed audit, error vs warning detection on invalid data, and `HubService.run_all()` idempotency + failed-ingestion isolation preserving existing rows).
- **Research history decision:** Deferred workspace-scoped research history persistence (AD-15); `POST /v1/ops/research` stays stateless.
- **Verification:** focused Data Hub **45 passed**; full Python **509 passed, 1 skipped**, **84.48%** coverage (`-W error::ResourceWarning`); `ruff check .` + `ruff format --check .` (**498 files**); `mypy src/ops` (**160 files**); web `typecheck`, `lint` (0 errors, 1 pre-existing warning), **13 files / 69 tests**, `build:web`.
- **Docs updated:** `IMPLEMENTATION_STATUS.md`, `ARCHITECTURE_DECISIONS.md` (AD-15), `SECURITY_REVIEW.md`, `TESTING_AND_QUALITY_REPORT.md`, `FINAL_ACCEPTANCE_REPORT.md`, `docs/daily_log.md`. No commits/pushes/paid calls performed. Phase 8 not started.

## 2026-12-22 — Phase 8: Security, Reliability and Production Hardening (PARTIAL)

- **Fixes (regression-tested first in `tests/unit/test_phase8_security.py`):**
  - `src/ops/gateway/rate_limit.py`: pruned expired empty keys and enforced bounded `max_keys` eviction (default `10,000`) in `MemoryRateLimiter`.
  - `src/ops/secrets/store.py`: replaced `write_text()` + `chmod()` with atomic `_write_private()` (`os.open(..., 0o600)` + `os.replace()`).
  - `src/ops/verifier/runner.py`: validated `--flag=value` path portions against traversal/absolute escapes and isolated `TMPDIR` per invocation via `tempfile.TemporaryDirectory(prefix="ops-verify-")`.
- **Execution isolation audit:** `bwrap`, `unshare`, and `docker` are present on host, but OS-level sandboxing is not yet wired or tested; untrusted code execution remains explicitly unsupported.
- **Verification:** focused security **40 passed**; full Python **516 passed, 1 skipped**, **84.48%** coverage (`-W error::ResourceWarning`); `ruff check .` + `ruff format --check .` (**499 files**); `mypy src/ops` (**160 files**); web `typecheck`, `lint` (0 errors, 1 pre-existing warning), **13 files / 69 tests**, `build:web`; `npm audit --audit-level=high` **0 vulnerabilities**. `pip-audit`/`safety`/`gitleaks` not installed locally.
- **Docs updated:** `SECURITY_REVIEW.md`, `IMPLEMENTATION_STATUS.md`, `ARCHITECTURE_DECISIONS.md` (AD-16), `TESTING_AND_QUALITY_REPORT.md`, `FINAL_ACCEPTANCE_REPORT.md`, `docs/daily_log.md`. No commits/pushes/paid calls performed. Phase 9 not started.

## 2026-12-22 — Phase 8 Final Security Closure (PARTIAL)

- **Sandbox primitive implemented & host-tested:** Added `src/ops/verifier/sandbox.py` (`is_bwrap_available`, `build_bwrap_command`, `make_rlimit_preexec`) and `tests/unit/test_phase8_sandbox.py`. Fixed two real issues caught during live host testing: `probe` list-splice bug in `is_bwrap_available()` and `/tmp` bind order masking `/tmp/*` workspaces. All **3/3** tests passed on the host kernel (workspace R/W works, sibling host secret hidden, network blocked under `--unshare-net`, `RLIMIT_FSIZE` enforced). Not yet wired as default in `Verifier.run` / `GitWorkspace`.
- **Scanning:** zero-dep regex secret scan across `src/`, `apps/web/src/`, `packages/`, `data_hub/` returned **0 hits**; `npm audit --audit-level=high` **0 vulnerabilities**; `pip-audit`/`safety`/`bandit`/`semgrep`/`gitleaks` not installed locally (**BLOCKED**).
- **HttpFetcher IP pinning:** Kept pre-connect DNS + redirect hop validation + post-connect peer-IP abort before reading body (`follow_redirects=False` default); residual TCP handshake risk remains documented rather than introducing a fragile custom `httpcore` dialer.
- **Verification:** Python **518 passed, 2 skipped (47.15s)**, **84.47%** coverage (`-W error::ResourceWarning`); `ruff check .` + `ruff format --check .` (**501 files**); `mypy src/ops` (**161 files**).
- **Docs updated:** `SECURITY_REVIEW.md`, `IMPLEMENTATION_STATUS.md`, `TESTING_AND_QUALITY_REPORT.md`, `FINAL_ACCEPTANCE_REPORT.md`, `docs/daily_log.md`. No commits/pushes/paid calls performed.

## 2026-12-22 — Phase 9: Product Integration and Professional UX (PARTIAL)

- **Audit:** Verified all 20 consolidated React routes across Workspace, AI Intelligence, Operations, and Utilities are already wired to real backend APIs; no uncontrolled rewrite performed.
- **UX polish:** Updated `apps/web/src/pages/AgentsPage.tsx` (added `SDLC Workflows` card and honest `sandboxed (fail-closed)` Workspace badge) and `apps/web/src/pages/WorkspacePage.tsx` (noted sandboxed network-off terminal and hook-disabled Git).
- **Playwright:** Added `tests/e2e_playwright/mission_history.spec.ts` verifying Research Hub, Benchmarks provenance, Agents sandbox/SDLC link, and Tasks workspace history in real Chromium (**1 passed, 5.2s** solo). Note: concurrent multi-worker Playwright runs share a single disposable gateway, so `mission_history.spec.ts` should run solo or with `--workers=1` when paired with `smoke.spec.ts`.
- **Verification:** web `typecheck`, `lint` (0 errors, 1 pre-existing warning), **13 files / 69 tests**, `build:web` (4.56s); `npm run test:a11y` (**82 combos / 0 violations / 0 overflow**); Python unchanged from Phase 8.6 (**525 passed, 1 skipped, 84.54% coverage**).
- **Docs updated:** `IMPLEMENTATION_STATUS.md`, `TESTING_AND_QUALITY_REPORT.md`, `FINAL_ACCEPTANCE_REPORT.md`, `docs/daily_log.md`. No commits/pushes/paid calls performed.

## 2026-12-22 — Phase 10: Production Readiness and Release Engineering (PARTIAL)

- **DB backup/restore:** Verified `sqlite3.Connection.backup()` → `PRAGMA integrity_check` → restore on a disposable copy of `.ops/ops.db` (**39 tables matched**, integrity `ok`, Alembic head `0003_optimizer_evaluations`). Original `.ops/` databases untouched.
- **Load & smoke:** Local in-process mock ASGI benchmark (100 req, 10×10 conc): `/healthz` **452.3 RPS** (p50 `18.80ms`, p95 `30.02ms`, p99 `31.12ms`); `/v1/models` **422.0 RPS** (p50 `20.24ms`, p95 `31.93ms`, p99 `33.09ms`). Eval smoke `--mock` passed (`.ops/eval/smoke_7.json`).
- **Artifacts & CI:** Verified `dist/SHA256SUMS` (`OK`), classic Studio (**31/31**), VS Code extension (**6/6**), `ops doctor` (healthy; 6 expected stale `limits.yaml` warnings, stale PID file), and audited `.github/workflows/ci.yml`. Set `workers: 1` in `playwright.config.ts`.
- **Docs updated:** `IMPLEMENTATION_STATUS.md`, `TESTING_AND_QUALITY_REPORT.md`, `FINAL_ACCEPTANCE_REPORT.md`, `docs/daily_log.md`. No commits/pushes/tags/deploys/paid calls performed.

## 2026-12-22 — Phase 11B: External Integration & Release Readiness (PARTIAL)

- **Fresh regression rerun:** host-kernel Python **526 passed, 1 skipped (47.31s)**, **84.55%** coverage (`-W error::ResourceWarning`); `ruff check`/`format --check` (**504 files**); `mypy src/ops` (**161 files**); web `typecheck`, `lint` (0 errors, 1 pre-existing warning), **13 files / 69 tests**, `build:web` (4.19s); seed audit **0 errors, 31 warnings**; `dist/SHA256SUMS` `OK`; `.vsix` `18K`.
- **Providers & scanners:** All 9 provider keys report `MISSING` (`ops keys list`); `gitleaks`/`semgrep` not installed on `PATH`. Noted Ubuntu 24.04 AppArmor unprivileged `bwrap` namespace risk for remote GitHub Actions CI.
- **Verdict:** Suitable for **local beta**; **not** production-ready while external/live validation, remote CI, independent pentesting, and staging soak testing remain open. No commits/pushes/tags/deploys/paid calls performed.

## 2026-12-22 — Phase 11C: Final Release Candidate Audit (PARTIAL)

- **Archive & version audit:** `dist/ops-0.1.0.dev1-linux-x86_64.tar.gz` (**CLEAN**, note: built `2026-12-21 21:19` before Phases 6–11A edits — rebuild before release); VS Code `.vsix` (**CLEAN**, 10 entries); versions consistent (`0.1.0.dev1` Python / `0.1.0` JS & VSIX).
- **Empirical `bwrap` CI check (nested sandbox without user namespaces):** **3 failed, 10 passed, 3 skipped** — confirms `Verifier.run` fails closed (`sandbox_status='unavailable'`, zero silent fallback); live-`bwrap` tests skip cleanly; host kernel passes **526/526** active tests.
- **No source/config/DB changes in Phase 11C.** Updated `FINAL_ACCEPTANCE_REPORT.md`, `IMPLEMENTATION_STATUS.md`, `TESTING_AND_QUALITY_REPORT.md`, `SECURITY_REVIEW.md`, `docs/daily_log.md`. No commits/pushes/tags/deploys/paid calls performed.

## 2026-12-22 — Phase 12: Final Release Preparation and Operator Handoff

- **Rebuilt Linux source archive:** `OPS_PACKAGE_MODE=source bash scripts/package_linux.sh` → `dist/ops-0.1.0.dev1-linux-x86_64.tar.gz` (**729,946 bytes**), SHA256 `618fb8d4d80c0f2921d39819f3dbef39f924aa8b699c084d5c8e7f9d41636e75` (`SHA256SUMS` `OK`). Content audit **CLEAN** (zero sensitive/runtime/cache files); includes Phases 6–11A backend modules (`events.py`, `workspace_history.py`, `fetch.py`, `validate.py`, `sandbox.py`); clean-copy extraction + `bash -n install.sh` **OK**.
- **Operator docs:** Added `docs/INSTALLATION.md` and `docs/TROUBLESHOOTING.md` (existing `OPERATOR_RUNBOOK.md` and `RELEASE_CHECKLIST.md` preserved).
- **Readiness decision:** **Local beta: READY.** **Controlled staging: CONDITIONAL.** **Public production: NOT READY.** No commits/pushes/tags/publishing/deployments/paid calls performed.

## 2026-12-22 — Phase 11A: Complete End-to-End Product Acceptance (PARTIAL)

- **P1 defects caught and fixed by live acceptance run:**
  - `src/ops/verifier/sandbox.py` + `src/ops/verifier/runner.py`: `build_bwrap_command()` hardcoded `PATH=/usr/local/bin:/usr/bin:/bin`, causing `python -m pytest -q` inside `bwrap` to invoke `/usr/bin/python` instead of `.venv/bin/python`. Added `extra_path_dirs` and prepended `Path(sys.executable).parent`; added regression test `test_verifier_prepends_venv_bin_to_sandbox_path`.
  - `scripts/live_lifecycle_acceptance.py`: updated `11_workspace_rollback` to send `"confirm": True` matching Phase 6's confirmation gate.
- **Verification:** `live_auth_acceptance.py` **15/15 passed**; `live_lifecycle_acceptance.py` (host kernel, live `bwrap`) **25/25 passed**; `npm run test:e2e` **12/12 steps passed**; host-kernel Python **526 passed, 1 skipped (46.13s)**, **84.55%** coverage (`-W error::ResourceWarning`); `ruff check .` + `ruff format --check .` (**504 files**); `mypy src/ops` (**161 files**).
- **Docs updated:** `IMPLEMENTATION_STATUS.md`, `TESTING_AND_QUALITY_REPORT.md`, `FINAL_ACCEPTANCE_REPORT.md`, `docs/daily_log.md`. No commits/pushes/tags/deploys/paid calls performed.

## 2026-12-22 — Phase 11B: External Integration & Release Readiness (PARTIAL)

- **Fresh regression rerun:** host-kernel Python **526 passed, 1 skipped (47.31s)**, **84.55%** coverage (`-W error::ResourceWarning`); `ruff check`/`format --check` (**504 files**); `mypy src/ops` (**161 files**); web `typecheck`, `lint` (0 errors, 1 pre-existing warning), **13 files / 69 tests**, `build:web` (4.19s); seed audit **0 errors, 31 warnings**; `dist/SHA256SUMS` `OK`; `.vsix` `18K`.
- **Providers & scanners:** All 9 provider keys report `MISSING` (`ops keys list`); `gitleaks`/`semgrep` not installed on `PATH`. Noted Ubuntu 24.04 AppArmor unprivileged `bwrap` namespace risk for remote GitHub Actions CI.
- **Verdict:** Suitable for **local beta**; **not** production-ready while external/live validation, remote CI, independent pentesting, and staging soak testing remain open. No commits/pushes/tags/deploys/paid calls performed.

## 2026-12-22 — Phase 11C: Final Release Candidate Audit (PARTIAL)

- **Archive & version audit:** `dist/ops-0.1.0.dev1-linux-x86_64.tar.gz` (**CLEAN**, note: built `2026-12-21 21:19` before Phases 6–11A edits — rebuild before release); VS Code `.vsix` (**CLEAN**, 10 entries); versions consistent (`0.1.0.dev1` Python / `0.1.0` JS & VSIX).
- **Empirical `bwrap` CI check (nested sandbox without user namespaces):** **3 failed, 10 passed, 3 skipped** — confirms `Verifier.run` fails closed (`sandbox_status='unavailable'`, zero silent fallback); live-`bwrap` tests skip cleanly; host kernel passes **526/526** active tests.
- **No source/config/DB changes in Phase 11C.** Updated `FINAL_ACCEPTANCE_REPORT.md`, `IMPLEMENTATION_STATUS.md`, `TESTING_AND_QUALITY_REPORT.md`, `SECURITY_REVIEW.md`, `docs/daily_log.md`. No commits/pushes/tags/deploys/paid calls performed.

## 2026-12-22 — Phase 12: Final Release Preparation and Operator Handoff

- **Rebuilt Linux source archive:** `OPS_PACKAGE_MODE=source bash scripts/package_linux.sh` → `dist/ops-0.1.0.dev1-linux-x86_64.tar.gz` (**729,946 bytes**), SHA256 `618fb8d4d80c0f2921d39819f3dbef39f924aa8b699c084d5c8e7f9d41636e75` (`SHA256SUMS` `OK`). Content audit **CLEAN** (zero sensitive/runtime/cache files); includes Phases 6–11A backend modules (`events.py`, `workspace_history.py`, `fetch.py`, `validate.py`, `sandbox.py`); clean-copy extraction + `bash -n install.sh` **OK**.
- **Operator docs:** Added `docs/INSTALLATION.md` and `docs/TROUBLESHOOTING.md` (existing `OPERATOR_RUNBOOK.md` and `RELEASE_CHECKLIST.md` preserved).
- **Readiness decision:** **Local beta: READY.** **Controlled staging: CONDITIONAL.** **Public production: NOT READY.** No commits/pushes/tags/publishing/deployments/paid calls performed. Phase 9 not started.

## 2026-12-22 — Phase 8.5: Sandbox Integration and Enforcement (PARTIAL)

- **Central policy & default enforcement:** Added `ExecutionPolicy` and `workspace_access` (`rw`/`ro`) to `src/ops/verifier/sandbox.py`; added `sandbox_required: bool = True` and `allow_network: bool = False` to `VerifierConfig` (`src/ops/config.py`). Wired `Verifier.run` (`src/ops/verifier/runner.py`) to run inside `bwrap` + POSIX `rlimit` (with read-only `sys.prefix`/`sys.base_prefix` binds for `.venv`), record `sandbox_status`/`failure_reason`, and **fail closed** when `bwrap` namespaces are unavailable (no silent fallback).
- **GitWorkspace hook protection:** Updated `src/ops/agents/git_tools.py` to pass `-c core.hooksPath=/dev/null -c core.fsmonitor=false` and `GIT_CONFIG_NOSYSTEM=1`.
- **Tests:** Added `tests/unit/test_phase85_sandbox_enforcement.py` (4 tests, all passed on host kernel including live `bwrap` R/W, `ro`, hidden secret, stripped env, blocked network, fail-closed missing `bwrap`, and blocked `.git/hooks/pre-commit`). Updated `test_phase8_security.py` `TMPDIR` assertion for sandboxed `/tmp`.
- **Verification:** host-kernel full Python **523 passed, 1 skipped (44.43s)**, **84.53%** coverage (`-W error::ResourceWarning`); `ruff check .` + `ruff format --check .` (**502 files**); `mypy src/ops` (**161 files**); web `typecheck`, `lint` (0 errors, 1 pre-existing warning), **13 files / 69 tests**, `build:web`.
- **Docs updated:** `SECURITY_REVIEW.md`, `ARCHITECTURE_DECISIONS.md` (AD-17), `IMPLEMENTATION_STATUS.md`, `TESTING_AND_QUALITY_REPORT.md`, `FINAL_ACCEPTANCE_REPORT.md`, `docs/daily_log.md`. No commits/pushes/paid calls performed.

## 2026-12-22 — Phase 8.6: Security Tooling and Final Risk Closure (PARTIAL)

- **Dependency & static scans (isolated scratch venv; `.venv/` untouched):**
  - `pip-audit` across 69 installed packages: **0 known vulnerabilities**.
  - `bandit -r src/ops -ll`: **0 HIGH**, 25 MEDIUM triaged (16 parameterized SQL constant builders, 4 blocklist `"0.0.0.0"` literals, 3 isolated `bwrap` `/tmp` targets, 1 loopback `healthz` `urlopen`, and 2 real XML `B314` gaps fixed).
  - Expanded secret scan across **905** tracked + untracked files: **0 hits**.
- **Fixes (test-first in `tests/unit/test_phase86_security.py`):** Rejected `<!DOCTYPE`/`<!ENTITY` in `src/ops/hub/ingest/news.py` and added `<!DOCTYPE`/`<!ENTITY` rejection + 5 MB XML read cap in `src/ops/uploads/text.py`.
- **Verification:** host-kernel Python **525 passed, 1 skipped (44.89s)**, **84.54%** coverage (`-W error::ResourceWarning`); `ruff check .` + `ruff format --check .` (**503 files**); `mypy src/ops` (**161 files**); `npm run test:a11y` (**82 combos / 0 violations / 0 overflow**); `npm audit --audit-level=high` **0 vulnerabilities**.
- **Docs updated:** `SECURITY_REVIEW.md`, `IMPLEMENTATION_STATUS.md`, `TESTING_AND_QUALITY_REPORT.md`, `FINAL_ACCEPTANCE_REPORT.md`, `docs/daily_log.md`. No commits/pushes/paid calls performed.

## 2026-12-22 — Phase 9: Product Integration and Professional UX (PARTIAL)

- **Audit:** Verified all 20 consolidated React routes across Workspace, AI Intelligence, Operations, and Utilities are already wired to real backend APIs; no uncontrolled rewrite performed.
- **UX polish:** Updated `apps/web/src/pages/AgentsPage.tsx` (added `SDLC Workflows` card and honest `sandboxed (fail-closed)` Workspace badge) and `apps/web/src/pages/WorkspacePage.tsx` (noted sandboxed network-off terminal and hook-disabled Git).
- **Playwright:** Added `tests/e2e_playwright/mission_history.spec.ts` verifying Research Hub, Benchmarks provenance, Agents sandbox/SDLC link, and Tasks workspace history in real Chromium (**1 passed, 5.2s** solo). Note: concurrent multi-worker Playwright runs share a single disposable gateway, so `mission_history.spec.ts` should run solo or with `--workers=1` when paired with `smoke.spec.ts`.
- **Verification:** web `typecheck`, `lint` (0 errors, 1 pre-existing warning), **13 files / 69 tests**, `build:web` (4.56s); `npm run test:a11y` (**82 combos / 0 violations / 0 overflow**); Python unchanged from Phase 8.6 (**525 passed, 1 skipped, 84.54% coverage**).
- **Docs updated:** `IMPLEMENTATION_STATUS.md`, `TESTING_AND_QUALITY_REPORT.md`, `FINAL_ACCEPTANCE_REPORT.md`, `docs/daily_log.md`. No commits/pushes/paid calls performed.

## 2026-12-22 — Phase 10: Production Readiness and Release Engineering (PARTIAL)

- **DB backup/restore:** Verified `sqlite3.Connection.backup()` → `PRAGMA integrity_check` → restore on a disposable copy of `.ops/ops.db` (**39 tables matched**, integrity `ok`, Alembic head `0003_optimizer_evaluations`). Original `.ops/` databases untouched.
- **Load & smoke:** Local in-process mock ASGI benchmark (100 req, 10×10 conc): `/healthz` **452.3 RPS** (p50 `18.80ms`, p95 `30.02ms`, p99 `31.12ms`); `/v1/models` **422.0 RPS** (p50 `20.24ms`, p95 `31.93ms`, p99 `33.09ms`). Eval smoke `--mock` passed (`.ops/eval/smoke_7.json`).
- **Artifacts & CI:** Verified `dist/SHA256SUMS` (`OK`), classic Studio (**31/31**), VS Code extension (**6/6**), `ops doctor` (healthy; 6 expected stale `limits.yaml` warnings, stale PID file), and audited `.github/workflows/ci.yml`. Set `workers: 1` in `playwright.config.ts`.
- **Docs updated:** `IMPLEMENTATION_STATUS.md`, `TESTING_AND_QUALITY_REPORT.md`, `FINAL_ACCEPTANCE_REPORT.md`, `docs/daily_log.md`. No commits/pushes/tags/deploys/paid calls performed.

## 2026-12-22 — Phase 11B: External Integration & Release Readiness (PARTIAL)

- **Fresh regression rerun:** host-kernel Python **526 passed, 1 skipped (47.31s)**, **84.55%** coverage (`-W error::ResourceWarning`); `ruff check`/`format --check` (**504 files**); `mypy src/ops` (**161 files**); web `typecheck`, `lint` (0 errors, 1 pre-existing warning), **13 files / 69 tests**, `build:web` (4.19s); seed audit **0 errors, 31 warnings**; `dist/SHA256SUMS` `OK`; `.vsix` `18K`.
- **Providers & scanners:** All 9 provider keys report `MISSING` (`ops keys list`); `gitleaks`/`semgrep` not installed on `PATH`. Noted Ubuntu 24.04 AppArmor unprivileged `bwrap` namespace risk for remote GitHub Actions CI.
- **Verdict:** Suitable for **local beta**; **not** production-ready while external/live validation, remote CI, independent pentesting, and staging soak testing remain open. No commits/pushes/tags/deploys/paid calls performed.

## 2026-12-22 — Phase 11C: Final Release Candidate Audit (PARTIAL)

- **Archive & version audit:** `dist/ops-0.1.0.dev1-linux-x86_64.tar.gz` (**CLEAN**, note: built `2026-12-21 21:19` before Phases 6–11A edits — rebuild before release); VS Code `.vsix` (**CLEAN**, 10 entries); versions consistent (`0.1.0.dev1` Python / `0.1.0` JS & VSIX).
- **Empirical `bwrap` CI check (nested sandbox without user namespaces):** **3 failed, 10 passed, 3 skipped** — confirms `Verifier.run` fails closed (`sandbox_status='unavailable'`, zero silent fallback); live-`bwrap` tests skip cleanly; host kernel passes **526/526** active tests.
- **No source/config/DB changes in Phase 11C.** Updated `FINAL_ACCEPTANCE_REPORT.md`, `IMPLEMENTATION_STATUS.md`, `TESTING_AND_QUALITY_REPORT.md`, `SECURITY_REVIEW.md`, `docs/daily_log.md`. No commits/pushes/tags/deploys/paid calls performed.

## 2026-12-22 — Phase 12: Final Release Preparation and Operator Handoff

- **Rebuilt Linux source archive:** `OPS_PACKAGE_MODE=source bash scripts/package_linux.sh` → `dist/ops-0.1.0.dev1-linux-x86_64.tar.gz` (**729,946 bytes**), SHA256 `618fb8d4d80c0f2921d39819f3dbef39f924aa8b699c084d5c8e7f9d41636e75` (`SHA256SUMS` `OK`). Content audit **CLEAN** (zero sensitive/runtime/cache files); includes Phases 6–11A backend modules (`events.py`, `workspace_history.py`, `fetch.py`, `validate.py`, `sandbox.py`); clean-copy extraction + `bash -n install.sh` **OK**.
- **Operator docs:** Added `docs/INSTALLATION.md` and `docs/TROUBLESHOOTING.md` (existing `OPERATOR_RUNBOOK.md` and `RELEASE_CHECKLIST.md` preserved).
- **Readiness decision:** **Local beta: READY.** **Controlled staging: CONDITIONAL.** **Public production: NOT READY.** No commits/pushes/tags/publishing/deployments/paid calls performed.

## 2026-12-22 — Phase 11A: Complete End-to-End Product Acceptance (PARTIAL)

- **P1 defects caught and fixed by live acceptance run:**
  - `src/ops/verifier/sandbox.py` + `src/ops/verifier/runner.py`: `build_bwrap_command()` hardcoded `PATH=/usr/local/bin:/usr/bin:/bin`, causing `python -m pytest -q` inside `bwrap` to invoke `/usr/bin/python` instead of `.venv/bin/python`. Added `extra_path_dirs` and prepended `Path(sys.executable).parent`; added regression test `test_verifier_prepends_venv_bin_to_sandbox_path`.
  - `scripts/live_lifecycle_acceptance.py`: updated `11_workspace_rollback` to send `"confirm": True` matching Phase 6's confirmation gate.
- **Verification:** `live_auth_acceptance.py` **15/15 passed**; `live_lifecycle_acceptance.py` (host kernel, live `bwrap`) **25/25 passed**; `npm run test:e2e` **12/12 steps passed**; host-kernel Python **526 passed, 1 skipped (46.13s)**, **84.55%** coverage (`-W error::ResourceWarning`); `ruff check .` + `ruff format --check .` (**504 files**); `mypy src/ops` (**161 files**).
- **Docs updated:** `IMPLEMENTATION_STATUS.md`, `TESTING_AND_QUALITY_REPORT.md`, `FINAL_ACCEPTANCE_REPORT.md`, `docs/daily_log.md`. No commits/pushes/tags/deploys/paid calls performed.

## 2026-12-22 — Phase 11B: External Integration & Release Readiness (PARTIAL)

- **Fresh regression rerun:** host-kernel Python **526 passed, 1 skipped (47.31s)**, **84.55%** coverage (`-W error::ResourceWarning`); `ruff check`/`format --check` (**504 files**); `mypy src/ops` (**161 files**); web `typecheck`, `lint` (0 errors, 1 pre-existing warning), **13 files / 69 tests**, `build:web` (4.19s); seed audit **0 errors, 31 warnings**; `dist/SHA256SUMS` `OK`; `.vsix` `18K`.
- **Providers & scanners:** All 9 provider keys report `MISSING` (`ops keys list`); `gitleaks`/`semgrep` not installed on `PATH`. Noted Ubuntu 24.04 AppArmor unprivileged `bwrap` namespace risk for remote GitHub Actions CI.
- **Verdict:** Suitable for **local beta**; **not** production-ready while external/live validation, remote CI, independent pentesting, and staging soak testing remain open. No commits/pushes/tags/deploys/paid calls performed.

## 2026-12-22 — Phase 11C: Final Release Candidate Audit (PARTIAL)

- **Archive & version audit:** `dist/ops-0.1.0.dev1-linux-x86_64.tar.gz` (**CLEAN**, note: built `2026-12-21 21:19` before Phases 6–11A edits — rebuild before release); VS Code `.vsix` (**CLEAN**, 10 entries); versions consistent (`0.1.0.dev1` Python / `0.1.0` JS & VSIX).
- **Empirical `bwrap` CI check (nested sandbox without user namespaces):** **3 failed, 10 passed, 3 skipped** — confirms `Verifier.run` fails closed (`sandbox_status='unavailable'`, zero silent fallback); live-`bwrap` tests skip cleanly; host kernel passes **526/526** active tests.
- **No source/config/DB changes in Phase 11C.** Updated `FINAL_ACCEPTANCE_REPORT.md`, `IMPLEMENTATION_STATUS.md`, `TESTING_AND_QUALITY_REPORT.md`, `SECURITY_REVIEW.md`, `docs/daily_log.md`. No commits/pushes/tags/deploys/paid calls performed.

## 2026-12-22 — Phase 12: Final Release Preparation and Operator Handoff

- **Rebuilt Linux source archive:** `OPS_PACKAGE_MODE=source bash scripts/package_linux.sh` → `dist/ops-0.1.0.dev1-linux-x86_64.tar.gz` (**729,946 bytes**), SHA256 `618fb8d4d80c0f2921d39819f3dbef39f924aa8b699c084d5c8e7f9d41636e75` (`SHA256SUMS` `OK`). Content audit **CLEAN** (zero sensitive/runtime/cache files); includes Phases 6–11A backend modules (`events.py`, `workspace_history.py`, `fetch.py`, `validate.py`, `sandbox.py`); clean-copy extraction + `bash -n install.sh` **OK**.
- **Operator docs:** Added `docs/INSTALLATION.md` and `docs/TROUBLESHOOTING.md` (existing `OPERATOR_RUNBOOK.md` and `RELEASE_CHECKLIST.md` preserved).
- **Readiness decision:** **Local beta: READY.** **Controlled staging: CONDITIONAL.** **Public production: NOT READY.** No commits/pushes/tags/publishing/deployments/paid calls performed.
