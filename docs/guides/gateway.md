# Gateway guide

The gateway is a local OpenAI-compatible HTTP server. It exposes virtual model aliases and routes each request across enabled providers using quota and hard constraints.

Run commands from the repository root (the directory containing `pyproject.toml`, `package.json`, and `src/`; on this machine `/home/cherry/Ops/ops`, not the parent `/home/cherry/Ops`). Relative `--config` paths and `.ops/` state resolve from the current directory.

## Start with the mock provider

```bash
. .venv/bin/activate
ops serve --mock
```

Default bind: `127.0.0.1:8787`. Options:

```bash
ops serve --config ops.yaml --host 127.0.0.1 --port 8787
```

`ops.yaml` is optional for the built-in defaults; when you pass `--config ops.yaml`, create it first with `cp ops.yaml.example ops.yaml`. A missing config path fails with an actionable error naming the resolved path and working directory.

Background service lifecycle:

```bash
ops start --mock       # writes .ops/ops.pid and waits for /healthz
ops status             # pid, port, health, recorded mock mode
ops restart            # stop + start using the recorded host, port, and mock mode
ops stop
```

`ops restart` preserves the recorded host, port, and mock mode from `.ops/ops.pid`. If a healthy gateway is already listening without a managed pid file, `ops start` reports that instead of starting a second instance or stopping the unmanaged process.

`--mock` forces the mock provider on without requiring keys or network access.

## Endpoints

- `GET /healthz` and `GET /health`: status, version, providers, catalogue count.
- `GET /v1/ops/version`: API name and OpenCode config examples.
- `GET /v1/ops/status`: quota snapshot and provider health.
- `GET /v1/models`: virtual aliases and enabled provider models.
- `POST /v1/chat/completions`: OpenAI-compatible chat, streaming, and tools.
- `POST /v1/ops/upload` and `POST /ops/files/upload`: JSON base64 upload with safe extraction and manifest.
- `GET /v1/ops/files`, `GET /v1/ops/files/{session_id}`, `DELETE /v1/ops/files/{session_id}`: upload session management.
- `POST /v1/ops/context`: rebuild the index and return a budgeted context preview.
- `POST /v1/ops/tasks` and `GET /v1/ops/tasks/{task_id}`: task intake and artifact metadata.
- `GET /v1/ops/decisions`: latest, session, or request decision records.
- `POST /v1/ops/verify`: run a configured project verification profile without accepting arbitrary commands.
- `POST /v1/ops/agents/run`: run a multi-step agent task from a task, project root, and optional session, task id, and verify flag.
- `POST /v1/ops/agents/{session_id}/resume`, `/cancel`, `/events`: resume from checkpoint, cancel, and read events.
- `GET /v1/ops/approvals`, `GET /v1/ops/approvals/{approval_id}`, and `POST /v1/ops/approvals/{approval_id}/decision`: list/get approval records and decide pending approvals (CSRF for decisions).
- `GET /v1/ops/checkpoints/{session_id}` and `GET /v1/ops/memory/{session_id}`: inspect checkpoints and memory files.
- `POST /v1/ops/research`: fetch allow-listed documentation for a library and version.
- `POST /v1/ops/plan`: build a deadline-aware schedule with p50/p90 ETA, confidence, risks, and options.
- `GET /v1/ops/forecast`: forecast request/token exhaustion by provider and model.
- `GET /v1/ops/gate`, `POST /v1/ops/gate/consent`, `POST /v1/ops/gate/estimate`: inspect gates, grant session consent, and estimate a model call.
- `GET /v1/ops/private`: show provider training policies and optionally classify a path.
- `GET /v1/ops/savings`: show the counterfactual savings report.

## Studio and local auth

- `GET /`: redirect to `/app/` when Studio is enabled.
- `GET /app/` and `/app/{client_route}`: Studio SPA with fallback to `index.html`.
- `GET /v1/ops/auth/status`, `POST /v1/ops/auth/signup|login|logout`, `GET /v1/ops/auth/session`: local accounts and sessions.
- `GET/PUT /v1/ops/studio/onboarding`: onboarding state.
- `GET /v1/ops/studio/dashboard`: dashboard snapshot.
- `GET/POST /v1/ops/studio/actions`: pause/resume/pin/unpin/force-switch/approve-paid.
- `GET/PUT /v1/ops/studio/settings`: mode, cap, private patterns, theme, telemetry, and provider keys.
- `POST /v1/ops/studio/providers/{name}/test`: local configuration check only.
- `POST /v1/ops/studio/providers/{name}/probe`: admin+CSRF live model-list probe; refreshes catalog metadata.
- `GET /v1/ops/studio/reports`: savings, calibration, forecasts, and stale provenance.
- `POST /v1/ops/studio/router/compare`: measured same-task comparison across up to
  `router.lab_max_models` models; requires CSRF; stores only a task digest, latency, tokens,
  cost, and an output digest (never prompt text or completions).
- `GET /v1/ops/studio/router/lab`: recent measured comparisons plus per-model circuit state;
  requires a session.
- `GET /v1/ops/events`: SSE snapshots; add `?once=1` for a single event. Read-only and session-authenticated.

First signup creates the local admin and sets an HttpOnly cookie. Mutations also need the `x-ops-csrf` header returned by signup/login/session. Keys are write-only. Full setup, screen map, and curl examples: `docs/guides/studio.md`. Reset a lost password locally with `ops auth reset --email admin@localhost`.

Once the first account exists, sensitive management routes (uploads, files, context, tasks, agents, checkpoints, memory, research, verification, consent, savings) require a session; mutating routes also require `x-ops-csrf`. Read-only local client routes stay open for the desktop and editor integrations: `/v1/ops/status`, `/v1/ops/decisions`, `/v1/ops/plan`, `/v1/ops/forecast`, `/v1/ops/gate`, `/v1/ops/private`, and `/v1/ops/version`.

The gateway validates `Host` and `Origin` on every request except `/healthz` and `/health`. Loopback names and `server.host` are accepted automatically; add reverse-proxy DNS names with `server.allowed_hosts`.

Virtual aliases: `auto`, `private`, `cheap`, `fast`.

Agent endpoints are documented in `docs/guides/agents.md`.

Uploads use JSON with base64 bytes; no multipart dependency is required. Uploaded text, repository text, and tool output are returned as untrusted evidence blocks in context previews.

## Non-streaming request

```bash
curl -sS http://127.0.0.1:8787/v1/chat/completions \
  -H 'content-type: application/json' \
  -d '{"model":"auto","messages":[{"role":"user","content":"Say OK."}]}'
```

Response headers include:

- `x-request-id`
- `x-ops-model`: selected provider model
- `x-ops-reason`: human-readable selection or switch reason

The body includes an `ops` object with provider, model, reason, switches, rate-limit data, deadline, classification, cascade levels, scoring terms, dropped candidates, and verification summary. Decision records are written as JSONL without prompt text and can be read locally with `ops explain --last`, `ops explain --session <id>`, or `ops explain --request <id>`.

## Decisions and verification

```bash
curl -sS 'http://127.0.0.1:8787/v1/ops/decisions?limit=5'
curl -sS 'http://127.0.0.1:8787/v1/ops/decisions?session_id=<session_id>'
curl -sS -b cookies.txt -X POST http://127.0.0.1:8787/v1/ops/verify \
  -H "x-ops-csrf: $CSRF" -H 'content-type: application/json' \
  -d '{"project_root":".","checks":["test"]}'
```

After the first account exists, verification requires the Studio session cookie and CSRF token
(see `docs/guides/studio.md` for the login and `CSRF` shell snippet). `POST /v1/ops/verify` rejects arbitrary `command`, `argv`, or `shell` fields. It resolves `project_root`, uses only configured project checks, and returns the allow-listed verifier result. Locally, the equivalent command is `ops verify --root . --check test`.

## Streaming request

```bash
curl -N http://127.0.0.1:8787/v1/chat/completions \
  -H 'content-type: application/json' \
  -d '{"model":"auto","stream":true,"stream_options":{"include_usage":true},"messages":[{"role":"user","content":"Say OK."}]}'
```

Events are raw OpenAI-shaped SSE:

```text
data: {...}

data: [DONE]

```

Retry/fallback happens only before the first streamed chunk. After streaming starts, an upstream failure is emitted as an error chunk and the stream closes.

## Tool calls

Tool definitions and assistant tool-call chunks preserve OpenAI field names: `index`, `id`, `type`, `function.name`, and fragmented `function.arguments`. Weak mock models reject tools; `mock/mid` and `mock/strong` support them.

## Resilience and retry-after

Router config bounds failures: `max_retries` (default 2, max 5), `retry_backoff_seconds`
(default 0.25), `retry_backoff_max_seconds` (default 2.0), `circuit_failure_threshold` (default 3),
and `circuit_cooldown_seconds` (default 30.0). Server and timeout errors retry the same candidate
with exponential backoff up to the retry limit; rate-limit and quota errors honor `Retry-After`
when safe and otherwise switch candidates. Repeated failures open a per-provider/model circuit
that skips the candidate until cooldown, then allows a half-open retry. Decision records and the
`ops` response object include `attempts` and `retries`. Circuit state is in memory and resets on
gateway restart. Streaming retries and switches happen only before the first chunk.

## Errors

Errors use OpenAI shape:

```json
{"error": {"message": "...", "type": "rate_limit_error", "param": null, "code": "rate_limit"}}
```

Validation errors return `400`. Provider errors preserve status where safe and include `x-ops-model` and `x-ops-reason`.

## Planning, forecasts, and gates

```bash
curl -sS http://127.0.0.1:8787/v1/ops/plan \
  -H 'content-type: application/json' \
  -d '{"task":"Fix the failing retry tests","deadline":"2h","project_root":".","files":[{"path":"src/retry.py","size":4096}]}'

curl -sS 'http://127.0.0.1:8787/v1/ops/forecast?provider=mock&model=strong'
curl -sS http://127.0.0.1:8787/v1/ops/gate
curl -sS 'http://127.0.0.1:8787/v1/ops/private?path=src/secret.py'
curl -sS 'http://127.0.0.1:8787/v1/ops/savings?days=7'
```

Plan responses include `eta_p50`, `eta_p90`, `confidence_label`, `risks`, `options`, and `is_estimate`. Apps must render these as estimates; see `docs/api/plan.md` and `SPEC.md` section 12. Consent is refused in `free_only` and mode changes are refused while a run is active. Private sessions use `ops/private`, which is local only.

## OpenCode

Use `opencode.jsonc.example` for installed OpenCode `1.18.3` and `opencode.v2.jsonc.example` for current v2 docs. Set the base URL to `http://127.0.0.1:8787/v1` and the API key to any non-empty placeholder value for the mock provider.
