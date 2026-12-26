# Day 08 conclusion — Studio, local accounts, and honest live status

Ops now has a usable local web Studio at `/app`: first-run admin setup, onboarding, a live dashboard, task intake, a deadline plan view, provider/key management, settings, and savings/calibration reports. The UI is a zero-build SPA served by the same FastAPI process as the OpenAI-compatible gateway, so there is no second server or remote CDN.

## What works

- Open `http://127.0.0.1:8787/app/` after `ops serve`; the first signup creates a local admin and later signups are refused.
- Onboarding records mode, preferred provider, optional Ollama model, agent client, and a mock self-test that marks setup complete.
- The dashboard shows the current decision, quota bars, refresh times, mode and spend, alerts, and the last 20 decisions, with pause/resume, approve-paid, pin, unpin, and force-switch controls.
- `/v1/ops/events` streams snapshots over Server-Sent Events at a configurable interval; the UI also has manual refresh.
- The plan view calls `POST /v1/ops/plan` and renders schedule rows, p50/p90 ETA, confidence, risks, paid approval, and at-risk options with a visible `is_estimate` badge.
- Providers show enabled/free/key-present state, model lists, key set/replace/remove, and a local configuration check.
- Settings persist mode, daily cap, private patterns, theme, and telemetry opt-in; reports show savings, calibration, forecasts, and stale provenance.
- Sessions use an HttpOnly cookie, server-side hashed tokens, CSRF headers on mutations, and a 15-minute lockout after five failures. Password reset is local CLI only.

## Evidence

- `pytest -q`: 193 passed, including 9 new PART_08 auth/Studio tests.
- `ruff check .`: all checks passed; `ruff format --check .`: clean.
- `mypy src/ops`: success, no issues in 102 source files.
- `pre-commit run --all-files`: ruff check, format, mypy, and pytest hooks passed.
- `node --check` passes for all four Studio modules; `node --test` in `web/studio` passes 5 helper tests.
- Browser-level auth, CSRF, lockout, onboarding, dashboard, settings, actions, reports, SSE, static serving, and auth-disabled API paths are covered offline.

## Acceptance status

| Requirement | Result |
|---|---|
| New user completes onboarding and a mock task in under five minutes | flow is implemented and tested at the API level; no timed human usability session was run |
| Live panel updates while a task runs; buttons change behaviour | SSE snapshots and pause/resume/pin/force-switch/approve-paid paths are tested; no live provider run |
| Upload shows manifest and rejects hostile files | supported by the existing upload API and tests; the Studio task screen links to API usage rather than embedding the uploader |
| Keys never appear in the UI after saving or in network logs | keys are write-only, masked as `set`/`missing`, and never returned; no browser network capture was performed |
| Playwright e2e green; Lighthouse accessibility >= 90 | not run; no browser harness in the offline environment |
| Estimate labels visible, not just JSON | every plan/forecast/report card carries an `is_estimate` label |

## Honest limitations

- Lighthouse and Playwright remain unexecuted, so accessibility and real-browser routing are reasoned from markup and API tests, not measured.
- Reports use tables and JSON blocks instead of charts; the task screen covers creation and visibility while uploads and agent runs stay on the API.
- No live provider, account, API key, or network call was used.
- Account lockout is local to one SQLite database and is not a distributed rate limiter.
- `secure_cookies` is off for loopback HTTP by default; enable it behind TLS.
- The refined token-specific forecast smoothing and isotonic calibration items from PART_07 remain deferred.

## Progress note for mentor/faculty feedback

The product now has a credible first-run story: create a local admin, finish onboarding, submit a task, inspect a plan, and watch decisions and quota without any hosted service. The design bet is still honesty over polish: impossible plans stay marked at risk, paid steps stay behind consent, and every estimate says so. Feedback sought: does the dashboard make the next decision obvious in ten seconds, and does the plan table explain an at-risk deadline without a tutorial?

## Next

Day 9 makes Ops installable: managed gateway service, polished CLI and `doctor`, a Tauri desktop shell with tray, and a VS Code extension. Inputs are recorded in `inputs/day09_inputs.md`.
