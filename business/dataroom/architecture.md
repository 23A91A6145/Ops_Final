# Architecture

Ops is a local, single-process control layer. The same gateway process serves the
OpenAI-compatible API, the Studio web app, and the control endpoints.

```
agent (OpenCode / Cline / Continue / Aider)
        │  OpenAI /v1/chat/completions
        ▼
┌──────────────────────────── Ops gateway ────────────────────────────┐
│ auth/session (Studio)   request-id   body limit   security headers   │
│        │                                                            │
│        ▼                                                            │
│  classifier → router (hard constraints → score → bandit)            │
│        │            │                                               │
│        │            ├── quota tracker (RPM/RPD/TPM/TPD, resets)     │
│        │            ├── Data Hub (limits/pricing/bench, provenance) │
│        │            └── gate (free_only / allow_paid + consent)     │
│        ▼                                                            │
│  provider adapters (mock, Ollama, OpenRouter, Groq, Gemini, ...)    │
│        │                                                            │
│        ▼                                                            │
│  verifier (allow-listed checks, no shell) → checkpoint/handoff      │
│        │                                                            │
│        ▼                                                            │
│  explain record (no prompt text) + SQLite stores (.ops/)            │
└─────────────────────────────────────────────────────────────────────┘
```

## Surfaces

- `ops` CLI: start/stop, doctor, quota, hub, task, explain, verify, plan, forecast, report.
- Studio (`/app/`): local auth, dashboard, onboarding, providers, reports, analytics.
- Desktop shell (Tauri, source), VS Code extension (source), Studio PWA (installable).

## Storage

- `.ops/` holds PID/logs, auth DB, gate state, traces, checkpoints, and the output workspace.
- SQLite uses WAL where concurrent reads matter.
- Keys use the OS keyring first, then an encrypted fallback file; never the repo.

## Trust boundaries

- The gateway trusts loopback clients by default; non-loopback binding requires a password.
- Uploaded files, repository text, and tool output are untrusted data.
- The verifier never executes commands from uploads and never uses a shell.

## Source map

- `src/ops/gateway/`, `src/ops/router/`, `src/ops/quota/`, `src/ops/verifier/`,
  `src/ops/agents/`, `src/ops/planner/`, `src/ops/studio/`, `src/ops/cli/`.
- `data_hub/` seeds and collectors; `eval/` harness; `web/studio/` PWA; `desktop/`;
  `extensions/vscode/`; `scripts/` packaging and docs.

See `SPEC.md` for the detailed contract.
