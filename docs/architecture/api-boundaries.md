# API boundaries and versioning

## 1. Surfaces

| Surface | Purpose | Status |
|---|---|---|
| `/v1/models`, `/v1/chat/completions` | OpenAI-compatible entry point (drop-in clients) | Implemented |
| `/v1/ops/*` | Product endpoints (auth, studio, tasks, agents, quota, gate, workspace, analytics, SSE) | Implemented |
| `/api/v1/*` | Stable typed façade for the React app and SDK | Implemented (P06 reads; bounded idempotent writes added 2026-12-20) |
| `/v1/ops/events`, `/v1/ops/agents/{id}/events` | Server-Sent Events streams | Implemented |

Rule (ADR-0007): the OpenAI-compatible surface stays stable; `/api/v1` must **delegate to the same
application services** as `/v1/ops` rather than duplicate logic.

## 2. Existing product endpoints (evidence)

- **Auth:** `GET /v1/ops/auth/status`, `POST .../signup|login|logout`, `GET .../session`.
- **Studio:** `onboarding` (GET/PUT), `dashboard`, `actions` (GET/POST), `settings` (GET/PUT),
  `providers/{name}/test`, `providers/{name}/probe`, `reports`, `analytics`, `analytics/export-preview`, `events`.
- **Version/status:** `version`, `status`, `decisions`, `verify`.
- **Tasks/files:** `tasks` (POST/GET), `tasks/{id}`, `upload`, `files` (+`/{session}`),
  `context`, `research`, `plan`, `forecast`.
- **Agents:** `agents/run`, `agents/{session}/resume|cancel|events`, `checkpoints/{session}`,
  `memory/{session}`.
- **Gate/quota:** `gate`, `gate/consent`, `gate/estimate`, `private`, `savings`.
- **Workspace:** `workspace/tree|file (GET/PUT)|search|root`.

## 3. Implemented `/api/v1` contract (reads + bounded writes)

Current status (2026-12-20): read resources are implemented and tested. Bounded mutations are
implemented by delegating to the same task and approval services:
`POST /api/v1/runs` creates a task (HTTP 201) and
`POST /api/v1/approvals/{approval_id}/decision` records an approval decision. Other mutations
still use `/v1/ops/*` until the remaining façade endpoints are added. Physical entity cutover is
still pending.

- **Resources:** `GET auth/status`, `auth/session`, `settings`, `workspaces`, `projects`,
  `conversations`, `conversations/{id}/messages`, `runs`, `runs/{id}`, `checkpoints`,
  `memory/{session}`, `approvals`, `providers`, `models`, `routing-decisions`, `usage`, `audit`.
  `POST runs` accepts the same task payload as `/v1/ops/tasks`; `POST approvals/{id}/decision`
  accepts `{decision, note}` and returns the workspace-scoped record with `resume_required`.
- **Delegation:** the façade calls the existing Studio/gateway handlers and services; it does not
  duplicate business rules. Tasks are mapped to `RUN`/`CONVERSATION`/`MESSAGE` read models;
  checkpoints and task rows carry durable ownership columns.
- **Versioning:** URL major (`/api/v1`); additive changes only within a major; deprecations
  announced and removed after a documented window.
- **Errors:** problem+json shape `{type, title, status, detail, trace_id}` via `ApiV1Error`;
  no stack traces or secrets. Legacy `/v1/ops/*` keeps its OpenAI-shaped errors.
- **Pagination:** cursor-based (`limit` 1–200, `cursor`, `sort`, `order`) with stable sort keys
  and `total`/`next_cursor`; filters are explicit (`q`, `status`, `provider`, `session_id`,
  `workspace_id`). Cross-workspace filters return `403`.
- **Idempotency:** `POST /runs` and `POST /approvals/{id}/decision` accept an optional
  `Idempotency-Key` header (1–255 characters). The scope key includes workspace, method, and
  path; request payload hash + response status/body are cached in SQLite (`api_idempotency`).
  Replays return the cached status/body with `Idempotency-Replayed: true`; reusing a key for a
  different payload returns `409` problem+json `idempotency_conflict`. Missing keys execute
  normally without replay storage.
- **Streaming:** `/v1/ops/events` remains the SSE surface until the façade adds streaming.

## 4. Auth and transport

- Session cookie `ops_session` (HttpOnly, SameSite) + CSRF token for state-changing requests.
- `Host` and `Origin` validated by middleware (`gateway/app.py`); loopback default bind.
- Upload paths capped and checked; MIME/type validated; no path traversal.
- CORS is same-origin by default; any cross-origin access is explicit and tested.

## 5. Boundaries and anti-corruption

```mermaid
flowchart LR
  UI["React / Studio"] -->|"/api/v1"| Facade["API façade"]
  SDK["External OpenAI clients"] -->|"/v1"| Compat["OpenAI-compatible adapter"]
  Facade --> Services["Application services"]
  Compat --> Services
  Services --> Domain["Router, agents, gates, store"]
```

- The façade validates/authorizes and maps to services; services own business rules.
- The OpenAI-compatible layer maps requests to the same services and returns OpenAI-shaped
  responses and errors.
- No domain imports from `gateway`; no ORM/business objects leak across the boundary.

## 6. Testing

- Contract tests per endpoint (shape, status, auth, pagination, errors).
- Negative tests: missing CSRF, expired session, cross-tenant access, oversized upload.
- Compatibility tests keep `/v1` responses stable across refactors.
- Façade mutation tests (`test_api_v1_mutations.py`) cover CSRF/role denial, workspace ownership,
  creation/decision responses, replay headers, key conflicts, and invalid payloads.
