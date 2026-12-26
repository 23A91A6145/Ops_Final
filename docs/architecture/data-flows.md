# Data flows

## 1. Login

```mermaid
sequenceDiagram
  participant U as User
  participant S as Studio / React
  participant G as Gateway
  participant A as Auth service
  participant D as auth.db
  U->>S: email + password
  S->>G: POST /v1/ops/auth/login
  G->>G: validate Host/Origin, body
  G->>A: verify credentials
  A->>D: load user + failures
  alt valid
    A->>D: create session (token hash, csrf, expiry)
    A-->>G: session + csrf
    G-->>S: Set-Cookie ops_session (HttpOnly) + csrf
    S-->>U: dashboard
  else locked/invalid
    A->>D: update login_failures
    A-->>G: 401/423
    G-->>S: safe error
  end
```

## 2. Coding run

```mermaid
sequenceDiagram
  participant U as User
  participant UI as UI
  participant G as Gateway
  participant O as Orchestrator
  participant P as Planner
  participant R as Router
  participant T as Tools/Verifier
  participant C as Checkpoints
  U->>UI: task + files + mode
  UI->>G: POST /v1/ops/agents/run (CSRF)
  G->>O: start run
  O->>P: plan(deadline, context)
  P-->>O: steps + estimates
  loop each step
    O->>C: save checkpoint(state, files)
    O->>R: select model (privacy, budget)
    R-->>O: model + explain
    O->>T: apply scoped tool calls
    T-->>O: diff + result
    O->>T: verify (allow-listed)
    T-->>O: pass | fail
    O-->>G: SSE events (routing, tool, usage)
    G-->>UI: stream events
  end
  O->>C: final checkpoint
  O-->>G: DONE | BLOCKED
  G-->>UI: done
```

Cancellation: `POST /v1/ops/agents/{id}/cancel` sets the token; the loop stops before the next tool
and persists a checkpoint. Resume reloads the latest checkpoint.

## 3. Gated provider call

```mermaid
sequenceDiagram
  participant O as Orchestrator/Router
  participant Q as Quota
  participant Gt as Gate
  participant A as Adapter
  participant P as Provider
  participant L as Usage ledger
  O->>Q: check limits (minute/day/concurrency)
  alt over limit
    Q-->>O: refuse + retry_after
  else allowed
    O->>Gt: privacy + paid consent check
    alt paid without consent or private content
      Gt-->>O: refuse (reason)
    else allowed
      Gt-->>O: allow
      O->>A: chat/stream (redacted payload)
      A->>P: HTTPS request
      P-->>A: response / error
      A->>L: record tokens + cost
      A-->>O: response / ProviderError
    end
  end
```

No silent fallback from free to paid; refusals surface a reason to the UI.

## 4. Upload and research

```mermaid
sequenceDiagram
  participant U as User
  participant G as Gateway
  participant E as Extractor
  participant X as Index/Memory
  U->>G: POST /v1/ops/upload (size/type checked)
  G->>E: extract text (bounded)
  E-->>G: text + metadata
  G->>X: store scoped + redacted
  G-->>U: file id
```

Uploaded and researched content is untrusted: it can inform answers but never changes permissions,
policies, or tool availability.
