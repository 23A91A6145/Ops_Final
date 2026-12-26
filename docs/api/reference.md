# API reference

Ops exposes an OpenAI-compatible chat API plus local control endpoints. The gateway binds to
`127.0.0.1:8787` by default.

## OpenAI-compatible

| Method | Path | Purpose |
|---|---|---|
| GET | `/healthz`, `/health` | status, version, providers, catalogue count |
| GET | `/v1/models` | virtual aliases and enabled provider models |
| POST | `/v1/chat/completions` | chat, streaming, and tool calls |

Virtual aliases: `auto`, `private`, `cheap`, `fast`. Streaming and tool-call fields keep their
OpenAI shape. Retries are bounded with backoff and per-model circuit breaking; rate-limit
responses honor `Retry-After` when safe. Retry/switch happens only before the first streamed
chunk. Responses include `attempts` and `retries`.

```bash
curl -sS http://127.0.0.1:8787/v1/chat/completions \
  -H 'content-type: application/json' \
  -d '{"model":"auto","messages":[{"role":"user","content":"Say OK."}]}'
```

## Control endpoints

| Method | Path | Purpose |
|---|---|---|
| GET | `/v1/ops/version` | API name and OpenCode config examples |
| GET | `/v1/ops/status` | quota snapshot and provider health |
| POST | `/v1/ops/upload`, `/ops/files/upload` | JSON base64 upload with safe extraction |
| GET/DELETE | `/v1/ops/files`, `/v1/ops/files/{session_id}` | upload session management |
| POST | `/v1/ops/context` | rebuild the index and return a context preview |
| POST/GET | `/v1/ops/tasks`, `/v1/ops/tasks/{task_id}` | task intake, persisted task-board listing, and artifact metadata |
| GET | `/v1/ops/decisions` | latest, session, or request decision records |
| POST | `/v1/ops/verify` | run a configured project check |
| POST | `/v1/ops/agents/run` | run a multi-step agent task |
| POST | `/v1/ops/agents/{session_id}/resume`, `/cancel`, `/events` | resume, cancel, read events |
| GET/POST | `/v1/ops/approvals`, `/v1/ops/approvals/{approval_id}`, `/v1/ops/approvals/{approval_id}/decision` | list/get approval records and decide pending approvals (CSRF for decisions) |
| GET | `/v1/ops/checkpoints/{session_id}`, `/v1/ops/memory/{session_id}` | inspect checkpoints/memory |
| POST | `/v1/ops/research` | fetch allow-listed documentation |
| POST | `/v1/ops/plan` | deadline-aware schedule (see `docs/api/plan.md`) |
| GET | `/v1/ops/forecast` | exhaustion forecast by provider and model |
| GET/POST | `/v1/ops/gate`, `/v1/ops/gate/consent`, `/v1/ops/gate/estimate` | gates, consent, estimate |
| GET | `/v1/ops/private` | training policies and optional path classification |
| GET | `/v1/ops/savings` | counterfactual savings report |
| GET/PUT/POST | `/v1/ops/workspace/{root,project,tree,file,file/upload,file/delete,search,changes,rollback,terminal}` | rooted project profile, guarded files, UTF-8 text upload, digest-checked delete, download, search, history, rollback, allow-listed terminal (CSRF on mutations) |
| GET/POST | `/v1/ops/workspace/git/{status,diff,branches,stage,commit,clone,operation}` | Git inspection, mutations, clone/branch import, and approval-gated destructive/remote operations (CSRF on mutations) |
| GET/POST | `/v1/ops/memory/index`, `/v1/ops/memory/index/search` | Scoped project memory index status/build and FTS5 search (CSRF on mutations) |
| GET/DELETE | `/v1/ops/memory/sessions`, `/v1/ops/memory/sessions/{session_id}` | Workspace-scoped session memory file inspection and deletion (CSRF on delete) |
| GET/POST/DELETE | `/v1/ops/workflows`, `/v1/ops/workflows/{id}` | Workspace-scoped SDLC workflows list/create/get/delete (CSRF on mutations) |
| POST/PATCH | `/v1/ops/workflows/{id}/status`, `/tasks`, `/tasks/{task_id}`, `/citations`, `/gates`, `/gates/{gate_id}/decision` | Workflow task board, citations (fact requires URL+excerpt), and approval gates (CSRF required) |
| GET | `/v1/ops/workflows/{id}/release-readiness` | Planning-only release readiness; returns blockers/config checks and never deploys/publishes |

## Studio and auth

| Method | Path | Purpose |
|---|---|---|
| GET | `/app/`, `/app/{client_route}` | Studio SPA |
| GET/POST | `/v1/ops/auth/status`, `/v1/ops/auth/signup|login|logout`, `/v1/ops/auth/session` | local accounts |
| GET/PUT | `/v1/ops/studio/onboarding` | onboarding state |
| GET | `/v1/ops/studio/dashboard` | dashboard snapshot |
| GET/POST | `/v1/ops/studio/actions` | pause/resume/pin/unpin/force-switch/approve-paid |
| GET/PUT | `/v1/ops/studio/settings` | mode, cap, private patterns, theme, telemetry, keys |
| GET | `/v1/ops/account/export` | session-scoped account data export (`ops.account-export.v1`) |
| POST | `/v1/ops/studio/providers/{name}/test` | local configuration check only |
| POST | `/v1/ops/studio/providers/{name}/probe` | admin+CSRF live model-list probe; updates catalog |
| GET | `/v1/ops/studio/reports` | savings, calibration, forecasts, stale provenance |
| POST | `/v1/ops/studio/router/compare` | measured same-task comparison; digests only, no prompt text |
| GET | `/v1/ops/studio/router/lab` | comparison history and circuit snapshot (session) |
| GET | `/v1/ops/events` | SSE snapshots; `?once=1` for one event |

`GET /v1/ops/account/export` requires a session and returns `schema: "ops.account-export.v1"` with the
caller account, onboarding/settings preferences, workspace-scoped projects (including archived),
tasks, project memory entries, workflow snapshots, and an explicit `redactions` list. Password
hashes, session/reset tokens, provider API keys, other workspaces, and server files outside the
workspace are excluded. The React `/settings` page wraps this endpoint as a JSON download.

Mutations require the `x-ops-csrf` header returned by signup/login/session. Keys are write-only.
Full examples: `docs/guides/gateway.md` and `docs/guides/studio.md`.

### Agent run and approvals

`POST /v1/ops/agents/run` accepts `task`, optional `project_root`, `session_id`, `task_id`, and
`verify`. `task_id` is stored on checkpoints and run responses.

- `GET /v1/ops/approvals?session_id=<id>&state=pending|approved|rejected`
- `GET /v1/ops/approvals/{approval_id}`
- `POST /v1/ops/approvals/{approval_id}/decision` with `{"decision":"approve"|"reject","note":"..."}`

Decision responses include the updated approval record and `resume_required`; resume is required
after either decision to continue the run. Approving re-applies the recorded staged diff only
if the workspace still matches its digest; drift blocks with
`approved diff no longer matches the workspace; re-plan required`.

## Errors

Errors use the OpenAI shape:

```json
{"error": {"message": "...", "type": "rate_limit_error", "param": null, "code": "rate_limit"}}
```

Validation errors return `400`. Provider errors preserve status where safe and include
`x-ops-model` and `x-ops-reason`.
