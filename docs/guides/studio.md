# Studio guide

Ops Studio is the local web console served by the gateway at `/app`. It uses the same origin, cookie jar, and mock/production providers as the OpenAI-compatible API.

## Start and first sign-in

```bash
. .venv/bin/activate
ops serve --mock
# open http://127.0.0.1:8787/app/
```

The first signup creates the local admin account and stores it in `storage.auth` (default `.ops/auth.db`). Later signups are refused; use login or the CLI reset. Accounts can be disabled with `auth.enabled: false`, in which case Studio opens without a session.

```bash
ops auth status
ops auth reset --email admin@localhost
```

`reset` prompts for the new password twice by default. It also creates a missing account, marks it admin, clears lockout, and revokes existing sessions.

## Screens

| Route | Purpose |
|---|---|
| `/onboarding` | Mode, preferred provider, agent client, and mock self-test. |
| `/home` | Current decision, quota bars, alerts, last 20 decisions, gate state, and session actions. |
| `/mission` | Renamed task inbox; create tasks, load a persisted task from the task board into the run form, and reopen stored sessions. |
| `/session` | Composer, transcript, run controls, and the plan/changes/proof/decisions/quota/Files inspector. |
| `/memory` | Per-user/project memory entries with trust labels, add/delete/clear, scoped FTS5 index build/search, retention/index stats, and session-memory file inspection/deletion. |
| `/workflows` | SDLC workflow board with persisted tasks, fact/assumption citations, approval gates, and a planning-only release-readiness check. |
| `/quota` | Quota map with per-provider bars, reset countdowns, and estimated spend. |
| `/models` | Provider state, models, key set/replace/remove, enable/disable, and local test. |
| `/router` | Router lab with explainable candidates, switches, measured same-task comparison, and circuit state. |
| `/planner` | Deadline plan table, p50/p90 ETA, confidence, risks, paid approval, and at-risk options. |
| `/insights` | Savings, calibration, forecast, provenance, and telemetry-gated export preview. |
| `/extensions` | Agent-client connection snippets, scoped to the current origin. |
| `/settings` | Server mode, daily cap, private patterns, telemetry opt-in, theme, accent, density, ambient effects, motion, and workspace-scoped account data export download. |

The Session inspector has plan, changes, proof, decisions, quota, and **Files** tabs; the React
Session page also exposes a **Workspace** tab. The workspace browses the active project root and
opens a guarded Monaco editor with search, diagnostics, save diff, and History rollback. It also
offers an allow-listed terminal, Git status/diff/stage/commit, guarded Git operations (approval
required), and clone/branch import. Saving and mutations write through the workspace API and
require CSRF. The composer and session form accept text attachments and browser voice input
(Chrome/Edge); both fall back to typing when unavailable.

## Workspace API

| Method | Path | Notes |
|---|---|---|
| GET | `/v1/ops/workspace/tree?root=.&path=.&depth=3` | Bounded tree of the project root. |
| GET | `/v1/ops/workspace/file?root=.&path=README.md` | Text file content with size/truncation flags. |
| PUT | `/v1/ops/workspace/file` | Write inside the root with optional `expected_sha256` optimistic concurrency; requires CSRF. |
| POST | `/v1/ops/workspace/file/upload` | Upload a UTF-8 text file as base64; refuses existing paths unless `overwrite` is true; requires CSRF. |
| POST | `/v1/ops/workspace/file/delete` | Delete a file; requires `expected_sha256` matching the current file digest. Requires CSRF. |
| GET | `/v1/ops/workspace/file/download?root=.&path=assets/app.js` | Download a file as bytes with `Content-Disposition`, SHA-256, and `no-store`; repository metadata and secret paths are blocked. |
| POST | `/v1/ops/workspace/search` | Text search; requires CSRF. |
| GET | `/v1/ops/workspace/root` | Configured workspace root and whether it exists. |
| GET | `/v1/ops/workspace/project?root=.` | Root validation plus detected languages, frameworks, and ignore files. |
| GET | `/v1/ops/workspace/changes?root=.` | Saved workspace changes with diffs and rollback state. |
| POST | `/v1/ops/workspace/rollback` | Restore a saved change; requires CSRF and matching current hash. |
| POST | `/v1/ops/workspace/terminal` | Allow-listed command with timeout/output cap and audit. |
| GET | `/v1/ops/workspace/git/status`, `/diff`, `/branches` | Git status, diff, and remote branch listing. |
| POST | `/v1/ops/workspace/git/stage`, `/commit` | Stage paths and commit changes; requires CSRF. |
| POST | `/v1/ops/workspace/git/clone` | Clone `https://` or absolute `file://` repository with branch selection. |
| POST | `/v1/ops/workspace/git/operation` | `reset`/`clean`/`push`/`pull`; first call returns a pending approval, retry with `approval_id` after approve. |

Paths cannot escape the project root, secrets such as `.env`/private keys and binary files are
refused for writes, and writes are rejected outside `write_files` for the agent. The terminal is
allow-listed and bounded, not a secure sandbox. Destructive or remote Git operations require an
explicit approval before execution; approvals are bound to the operation, arguments, and root
and can be consumed once.

## Memory API

| Method | Path | Notes |
|---|---|---|
| GET | `/v1/ops/memory/entries?root=.` | Scoped project memory entries, retention, stats, index status, and policy text. |
| POST | `/v1/ops/memory/entries` | Add an entry; `source=user` is trusted, other sources are untrusted evidence only. Requires CSRF. |
| DELETE | `/v1/ops/memory/entries/{entry_id}?root=.` | Delete an entry in the caller's workspace/user/project scope. Requires CSRF. |
| POST | `/v1/ops/memory/clear` | Delete all entries for the scope and optionally its index rows. Requires CSRF. |
| GET | `/v1/ops/memory/sessions` | Workspace-scoped session memory files (redacted). |
| DELETE | `/v1/ops/memory/sessions/{session_id}` | Delete one session's memory files. Requires CSRF. |
| GET | `/v1/ops/memory/index?root=.` | Scoped index status with ignore-file and exclude-glob context. |
| POST | `/v1/ops/memory/index` | Build/refresh the scoped FTS5 index using ignore rules and secret-file exclusions. Requires CSRF. |
| POST | `/v1/ops/memory/index/search` | Scoped FTS5 search. Requires CSRF. |

Memory is isolated by `(workspace_id, user_id, absolute project root)`. Entries reject the
policy kind, redact secret-like strings, retain only the newest configured `max_items` per
scope, and label non-user sources untrusted. Context injection includes memory only as
delimited evidence with lower priority than trusted rules; poisoning tests verify that
untrusted text cannot alter policy or the system/task/plan blocks. Embeddings are deterministic
local hash vectors and opt-in (`index.use_embeddings`); provider-backed embedding quality is not
verified.

## Workflow API (P12 local implementation)

| Method | Path | Notes |
|---|---|---|
| GET | `/v1/ops/workflows?status=&limit=` | List workspace-scoped workflow boards. |
| POST | `/v1/ops/workflows` | Create workflow (`title`, `goal`, optional `root`). Requires CSRF. |
| GET | `/v1/ops/workflows/{id}` | Snapshot with tasks, citations, and gates. |
| POST | `/v1/ops/workflows/{id}/status` | Update workflow status. Requires CSRF. |
| DELETE | `/v1/ops/workflows/{id}` | Delete a workflow board. Requires CSRF. |
| POST | `/v1/ops/workflows/{id}/tasks` | Add a task (stage/status/priority/risk/estimate). Requires CSRF. |
| PATCH | `/v1/ops/workflows/{id}/tasks/{task_id}` | Update a task. Requires CSRF. |
| POST | `/v1/ops/workflows/{id}/citations` | Add a fact/assumption citation. Facts require `source_url` + `excerpt`. Requires CSRF. |
| POST | `/v1/ops/workflows/{id}/gates` | Request an approval gate. Requires CSRF. |
| POST | `/v1/ops/workflows/{id}/gates/{gate_id}/decision` | Approve/reject a pending gate (conflicts on re-decision). Requires CSRF. |
| GET | `/v1/ops/workflows/{id}/release-readiness` | Planning-only readiness check. Returns blockers/config checks; **never deploys, publishes, tags, or pushes**. |

## Auth and CSRF

| Method | Path | Notes |
|---|---|---|
| GET | `/v1/ops/auth/status` | `enabled`, `has_users`, `signed_in`, `user`. |
| POST | `/v1/ops/auth/signup` | First-run admin only; sets the session cookie. |
| POST | `/v1/ops/auth/login` | Password login; lockout after five failures in 15 minutes. |
| POST | `/v1/ops/auth/logout` | Requires `X-Ops-CSRF`; revokes the session. |
| GET | `/v1/ops/auth/session` | Current user, CSRF token, onboarding, and settings. |
| GET | `/v1/ops/account/export` | Session-scoped account data export (`ops.account-export.v1`); excludes secrets, tokens, API keys, and other workspaces. |
| GET | `/v1/ops/studio/onboarding` | Onboarding state and provider rows. |
| PUT | `/v1/ops/studio/onboarding` | Merge onboarding fields; requires CSRF. |
| GET | `/v1/ops/studio/dashboard` | Dashboard snapshot. |
| GET/POST | `/v1/ops/studio/actions` | List or apply pause/resume/pin/unpin/force-switch/approve-paid. |
| GET/PUT | `/v1/ops/studio/settings` | Read or update mode, cap, patterns, theme, telemetry, providers. |
| POST | `/v1/ops/studio/providers/{name}/test` | Local configuration check; no network probe. |
| POST | `/v1/ops/studio/providers/{name}/probe` | Admin+CSRF live model-list probe; updates model catalog. |
| GET | `/v1/ops/studio/reports` | Savings, calibration, forecasts, and stale provenance. |
| POST | `/v1/ops/studio/router/compare` | CSRF-guarded measured comparison; stores digests, not prompts. |
| GET | `/v1/ops/studio/router/lab` | Session-gated comparison history and circuit state. |
| GET | `/v1/ops/events` | SSE snapshots; `?once=1` closes after one event. |

The React app at `/next` now serves functional `/quota`, `/router`, `/mission` (approval inbox plus
persisted task board), `/session` workspace tools, `/memory`, `/workflows`, `/models`, `/planner`,
`/insights`, `/extensions`, `/projects`, and `/settings` (server settings and account export)
against the same APIs. Planner/savings estimates and unverified VS Code/Desktop native surfaces are
labelled honestly; the unused `ComingSoonPage.tsx` placeholder was removed.

Mutating requests need the session cookie and the CSRF token returned by signup/login/session:

```bash
curl -sS -c cookies.txt http://127.0.0.1:8787/v1/ops/auth/login \
  -H 'content-type: application/json' \
  -d '{"email":"admin@localhost","password":"your local password"}'

CSRF=$(curl -sS -b cookies.txt http://127.0.0.1:8787/v1/ops/auth/session | python -c 'import json,sys; print(json.load(sys.stdin)["csrf"])')

curl -sS -b cookies.txt -X PUT http://127.0.0.1:8787/v1/ops/studio/settings \
  -H "x-ops-csrf: $CSRF" -H 'content-type: application/json' \
  -d '{"theme":"light"}'
```

Cookies are HttpOnly and SameSite=Lax. Non-loopback binds force `Secure` cookies; on loopback behind
TLS, set `auth.secure_cookies: true`.

## Dashboard actions

- `pause` / `resume` stop or allow chat requests for a session id (`studio-live` by default).
- `pin` requires a model id such as `mock/weak`; `unpin` removes it.
- `force-switch` pins the model for one request, then clears.
- `approve-paid` grants session consent; this is refused in `free_only`.

```bash
curl -sS -b cookies.txt -X POST http://127.0.0.1:8787/v1/ops/studio/actions \
  -H "x-ops-csrf: $CSRF" -H 'content-type: application/json' \
  -d '{"session_id":"studio-live","action":"pin","model":"mock/weak"}'
```

## Live events and estimates

`GET /v1/ops/events` emits `id:` and `data:` lines every `studio.event_interval_seconds` (default 1 second) with gate, quota, forecast, decision, and agent-event summaries. The browser reconnects automatically. A manual Refresh button is the fallback.

Studio applies live snapshots without repainting the page: the status bar is patched in place, and the full view is only re-rendered when the visible data actually changes. The `view-in` transition is reserved for route changes, so idle sessions do not blink. Appearance defaults to the high-contrast **Obsidian** dark theme; Aurora, Midnight, Graphite, Ember, and Daylight remain available, along with an ambient-effects toggle.

Every plan, forecast, savings, and calibration value is labelled `is_estimate`. Do not present p50 as a promise or hide an infeasible deadline; use the at-risk options and paid approval flow. Router Lab comparisons are the opposite category: each result is labelled `measured: true`, `is_estimate: false`, and records actual latency, token counts, configured-price cost, and an output digest for that gateway run. Blocked candidates (disabled provider, paid in `free_only`, remote in `local_only`, open circuit) are reported without a network call.

## Keys and provider testing

Provider keys are submitted only through `PUT /v1/ops/studio/settings` with `providers.<name>.api_key`. The endpoint stores them with the existing secret store and never returns them; the UI shows only `set` or `missing`. Keys are not written to SQLite, logs, exports, or the DOM. React `/models` exposes the same save (and remove) form for admins/owners; it is hidden for mock providers and non-admin roles.

The provider Test button checks local configuration only. A real network check requires a normal chat request; unit tests stay on the mock provider.

## Security headers and configuration

Studio responses include `X-Content-Type-Options: nosniff`, `Referrer-Policy: same-origin`, `X-Frame-Options: DENY`, and a self-only CSP. The UI uses no external CDNs, fonts, or tracking scripts. The gateway also rejects unknown `Host` headers and cross-origin `Origin` headers; add a reverse-proxy hostname to `server.allowed_hosts` if you use one.

Relevant `ops.yaml` sections:

```yaml
auth:
  enabled: true
  session_ttl_seconds: 43200
  max_failures: 5
  failure_window_seconds: 900
  lockout_seconds: 900
  pbkdf2_iterations: 600000
  min_password_length: 10
studio:
  enabled: true
  event_interval_seconds: 1.0
```

The gateway still binds to `127.0.0.1` by default. Non-loopback binding requires the existing server password.

## Verification semantics

A run with the verifier enabled executes the allow-listed commands from the project profile
(`ops.project.yaml`, or inferred from `pyproject.toml`, `package.json`, `go.mod`, or
`Cargo.toml`). The Studio reports one of three outcomes in the Proof tab:

- **passed** — every configured command ran and passed.
- **failed** — at least one configured command ran and failed; the run is blocked with the diff
  preserved for inspection.
- **not configured** — the project has no test/lint/build command. The run is **not** blocked
  and is recorded as unverified. Add a command with `ops init` in the project directory, or add
  a test script to `pyproject.toml`/`package.json`, then run verification again.

Ops never invents a placeholder command. A project with no detectable test command is left
unverified instead of being marked failed.

## Acceptance run

Use this one-pass checklist after changing auth, routing, or workspace code. It assumes the
mock provider so it runs offline.

```bash
# 1. Start a fresh gateway + workspace (mock only).
ops serve --mock --port 8803
# 2. Open http://127.0.0.1:8803/app/ in a clean browser profile.
```

1. **First-run auth** — the signup form shows the 10-character minimum; a short or mismatched
   password is rejected without losing the email; the reveal toggle works; signup lands on
   onboarding.
2. **Onboarding** — choose a mode, acknowledge the privacy note on step 2, pick an agent, run the
   mock self-test, then Finish. You land on `/home` with a visible Sign out control.
3. **Session lifecycle** — reload the tab and confirm you stay signed in. Change a draft, wait for
   a live refresh, and confirm the text/root/attachments survive.
4. **Routes** — visit every route in the table above; each title updates and the view renders
   without console errors. Entering `#/unknown` normalises back to the current route.
5. **Run + verify** — start a task from the composer with **verify** checked. On a project with no
   test command the Proof tab must say **not configured** (not failed). Add a test script and
   re-run to see **passed**/**failed**.
6. **Workspace** — open a file in the Files/Workspace tab, edit it, save, inspect the diff and
   History, and reload to confirm the change persists. Try a disallowed terminal command (must be
   rejected), stage/commit a change, and trigger `git reset` (must stop for approval). Roll back a
   saved change and confirm history records the rollback. Attaching a file must not clear the
   composer text.
7. **Memory** — open `/memory`, add a user note and an untrusted repo note, and confirm trust
   labels differ. Build the scoped index, search for a kept file (secret/ignored files absent),
   delete an entry, and delete a session memory snapshot. Clear project memory and confirm
   entries and scoped index rows are gone.
8. **Insights/export** — export preview is hidden until telemetry opt-in is enabled; enabling it
   reveals the preview without a 409.
9. **Session expiry** — delete the session cookie (or wait for TTL) and trigger any action. The
   app returns to the auth screen with a notice instead of a broken shell.
10. **Sign out** — the rail control returns to `#/home` auth and stops the event stream.

## Limitations

- Playwright and Lighthouse are not installed or run in the offline environment.
- Uploads and agent runs are available through the API; the task screen covers creation and visibility.
- Report charts are tables/JSON blocks, not plotted charts.
- Lockout is local to one auth database and is not a distributed limiter.
