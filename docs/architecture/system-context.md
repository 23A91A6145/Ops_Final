# System context and trust boundaries

## 1. Context diagram

```mermaid
flowchart LR
  Dev["Developer / Operator"]
  subgraph Trusted["Trusted local machine"]
    Studio["Studio SPA (vanilla) /app"]
    Next["React app (hybrid) /next"]
    CLI["Ops CLI"]
    VSC["VS Code extension"]
    Desktop["Tauri desktop shell"]
    Gateway["FastAPI gateway"]
    Core["Agent runtime, router, planner, gates"]
    DB[("SQLite stores")]
    Secrets[("OS keyring / encrypted keystore")]
    FS[("Project workspace")]
  end
  subgraph External["External / untrusted"]
    Providers["Provider APIs"]
    Ollama["Local Ollama runtime"]
    Web["Web research and uploaded content"]
  end
  Dev --> Studio
  Dev --> Next
  Dev --> CLI
  Dev --> VSC
  Dev --> Desktop
  Studio -->|"HTTP + cookie + CSRF"| Gateway
  Next -->|"HTTP + cookie + CSRF"| Gateway
  VSC --> Gateway
  Desktop --> Studio
  Gateway --> Core
  Core --> DB
  Core --> Secrets
  Core -->|"rooted file tools"| FS
  Core -->|"gated calls"| Providers
  Core -->|"gated calls"| Ollama
  Core -->|"untrusted data"| Web
```

## 2. Trust zones

| Zone | Contents | Trust |
|---|---|---|
| **Z0 — Operator** | Human decisions, approvals, credentials entry | Trusted for intent; input still validated |
| **Z1 — Application** | Gateway, agents, router, gates, store, verified UI code | Trusted code |
| **Z2 — Model output** | Plans, code, tool calls, review findings | **Untrusted data** |
| **Z3 — Provider response** | Streamed/JSON completions, headers | **Untrusted data** |
| **Z4 — Retrieved content** | Repo files, uploads, web results, tool output | **Untrusted data** |
| **Z5 — Execution** | Filesystem writes, verifier commands | Mediated, gated, audited |

Crossing rules:
- Z2/Z3/Z4 → Z1 only through validated schemas and allow-lists.
- Z1 → Z5 only through rooted tools, allow-listed commands, size/time caps, and approval gates.
- Z1 → external only through provider adapters with quota/privacy/consent checks.
- Secrets move Z0 → encrypted store; never into Z2/Z3/Z4, logs, or exports.

## 3. Actors

- **Developer:** creates tasks, reviews diffs, approves paid/risky actions.
- **Operator:** configures providers/limits, runs the service, backs up data.
- **Coding agent:** proposes and executes scoped tools under Z1 mediation.
- **Provider:** external model service; availability and limits are dynamic.
- **Local runtime:** Ollama; treated as a provider with the same capability contract.

## 4. Deployment topology (MVP)

```mermaid
flowchart TB
  Browser["Browser"] -->|"loopback 127.0.0.1:8787"| GW["Gateway (uvicorn)"]
  GW --> SQLite[(".ops/*.db")]
  GW --> Keyring[("keyring / .ops/keys")]
  GW --> Worktree[("project root")]
  GW -->|"optional"| Ollama["127.0.0.1:11434"]
  GW -->|"consent only"| Cloud["Provider APIs"]
```

Default bind is loopback; non-loopback requires `server.password`. `Host`/`Origin` are validated
(`src/ops/gateway/app.py`, `ops.yaml.example`).
