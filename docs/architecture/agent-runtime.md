# Agent runtime

## 1. Current implementation

`src/ops/agents/orchestrator.py` runs a strict state machine with checkpoints, resume, and a
cancellation token. Supporting modules: `planner/`, `agents/{coding,research,reviewer,executor,
workspace}.py`, `handoff/{checkpoint,compactor,toolformat}.py`, `verifier/`.

### States (implemented)

```mermaid
stateDiagram-v2
  [*] --> INTAKE
  INTAKE --> PLAN
  PLAN --> STEP_LOOP
  STEP_LOOP --> VERIFY
  VERIFY --> NEXT
  VERIFY --> ESCALATE
  ESCALATE --> STEP_LOOP
  NEXT --> STEP_LOOP
  NEXT --> DONE
  STEP_LOOP --> BLOCKED
  VERIFY --> BLOCKED
  BLOCKED --> [*]
  DONE --> [*]
```

- `BLOCKED` covers cancellation, budget/privacy refusal, failed verification beyond limits, and
  unrecoverable errors; `run.summary` records the cause.
- Checkpoints persist `state`, `summary`, `todos`, `files`, optional patch (path + sha256), router
  and verification payloads (`handoff/checkpoint.py`).
- `resume(session_id)` reloads the latest checkpoint and continues; `cancel()` sets the token.

## 2. Runtime contract (implemented, P09)

The implemented `OrchestratorState` enum is `INTAKE`, `PLAN`, `STEP_LOOP`, `AWAITING_APPROVAL`,
`VERIFY`, `ESCALATE`, `NEXT`, `DONE`, and `BLOCKED`. `AWAITING_APPROVAL` is persisted through the
approval store and staged-apply path; `BLOCKED` covers cancellation, budget/privacy refusal,
verification failure beyond limits, and unrecoverable errors. A future refinement may split
unrecoverable `FAILED` from policy `BLOCKED`, but that state is not present today.

```mermaid
stateDiagram-v2
  [*] --> INTAKE
  INTAKE --> PLAN
  PLAN --> AWAITING_APPROVAL: paid or high-risk
  PLAN --> STEP_LOOP
  AWAITING_APPROVAL --> STEP_LOOP: approved
  AWAITING_APPROVAL --> BLOCKED: denied or drift
  STEP_LOOP --> VERIFY
  VERIFY --> STEP_LOOP: retry (bounded)
  VERIFY --> NEXT: pass
  VERIFY --> ESCALATE: model/strategy change
  ESCALATE --> STEP_LOOP
  NEXT --> STEP_LOOP: more steps
  NEXT --> DONE
  STEP_LOOP --> BLOCKED: budget/privacy/policy/cancel/error
  BLOCKED --> [*]
  DONE --> [*]
```

### Guarantees

1. **Bounded:** max steps, per-step timeout, global deadline; exceeding → `BLOCKED`.
2. **Resumable:** checkpoint before and after each step; resume is idempotent.
3. **Cancellable:** token checked at step boundaries and before tool calls.
4. **Auditable:** every transition emits a typed event with `run_id`, `step_index`, `state`,
   timestamp, and redacted data.
5. **Consent-gated:** paid spend and high-risk mutations create an `APPROVAL` record first.
6. **Permission-scoped:** tool calls are validated against the active role/workspace.

## 3. Event schema (SSE)

```json
{"event":"routing","run_id":"...","step":1,"model":"...","reason":"...","candidates":[]}
{"event":"tool","run_id":"...","step":1,"tool":"edit_file","status":"started","path":"src/x.py"}
{"event":"approval","run_id":"...","kind":"git_commit","state":"requested","approval_id":"..."}
{"event":"usage","run_id":"...","tokens_in":1200,"tokens_out":300,"cost":0.0}
{"event":"done","run_id":"...","state":"DONE"}
```

Clients reconnect with `Last-Event-ID`; the server replays buffered events (bounded).

## 4. Context and handoff

- `context/builder.py` packs history, files, and memory under a token budget, dropping lowest
  value first and redacting secrets.
- `handoff/compactor.py` summarizes old turns; `handoff/toolformat.py` normalizes tool calls.
- Memory reads are scoped per user/project; untrusted content is never promoted to instructions.

## 5. Failure handling

| Failure | Behaviour |
|---|---|
| Provider rate limit | Backoff with `retry_after`; router may fail over |
| Privacy/budget refusal | `BLOCKED` with reason; no silent paid fallback |
| Verification failure | Bounded retry, then `ESCALATE`, then `BLOCKED` |
| Cancelled | Stop before next tool; persist checkpoint; `BLOCKED` (cancelled) |
| Process crash | Resume from last checkpoint |
