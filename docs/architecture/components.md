# Component architecture

## 1. Component diagram

```mermaid
flowchart TB
  subgraph Frontend
    Studio["Studio SPA\nweb/studio"]
    ReactApp["React app\napps/web"]
    Contracts["Shared contracts\npackages/contracts"]
    Studio --> Contracts
    ReactApp --> Contracts
  end

  subgraph Gateway["FastAPI gateway (src/ops/gateway)"]
    App["app.py\nHost/Origin, auth middleware"]
    Routes["routes.py\n/v1 chat, models, agents"]
    StudioAPI["studio.py\n/v1/ops studio, settings, SSE"]
    TasksAPI["tasks/api.py\n/v1/ops/tasks, plan, verify"]
  end

  subgraph Core
    Auth["auth/service.py"]
    Providers["providers/*"]
    Router["router/*"]
    Planner["planner/*"]
    Quota["quota/*"]
    Gate["gate/*"]
    Agents["agents/*"]
    Handoff["handoff/*"]
    Context["context/*"]
    Memory["memory/*"]
    Index["index/*"]
    Verifier["verifier/*"]
    Analytics["analytics/*"]
    Store["store/*"]
    Secrets["secrets/*"]
  end

  Studio --> Gateway
  ReactApp --> Gateway
  App --> Routes
  App --> StudioAPI
  App --> TasksAPI
  Routes --> Providers
  Routes --> Router
  Routes --> Gate
  StudioAPI --> Auth
  StudioAPI --> Analytics
  StudioAPI --> Store
  TasksAPI --> Planner
  TasksAPI --> Agents
  TasksAPI --> Verifier
  Agents --> Handoff
  Agents --> Context
  Agents --> Memory
  Agents --> Index
  Agents --> Router
  Router --> Quota
  Router --> Gate
  Router --> Providers
  Providers --> Secrets
  Auth --> Store
```

## 2. Backend modules (current)

| Module | Responsibility | Key files |
|---|---|---|
| `gateway` | HTTP app, auth middleware, OpenAI-compatible + product routes, SSE | `app.py`, `routes.py`, `studio.py`, `state.py` |
| `auth` | Local users, PBKDF2, sessions, CSRF, lockout | `auth/service.py` |
| `providers` | Registry, mock, OpenAI-compatible adapter, URLs | `providers/*` |
| `router` | Classifier, scoring, cascade, bandit, priors, explain | `router/*` |
| `quota` | Limits, tracker, forecast, headers, concurrency | `quota/*` |
| `planner` | Deadline plans, estimates | `planner/*` |
| `gate` | Cost consent, privacy patterns | `gate/*` |
| `agents` | Orchestrator, planner/coding/research/reviewer, executor, workspace | `agents/*` |
| `handoff` | Checkpoints, compaction, tool format | `handoff/*` |
| `context` | Token-budgeted context builder | `context/builder.py` |
| `memory` | Redacted project memory files | `memory/files.py` |
| `index` | Retrieval, symbols, embeddings | `index/*` |
| `verifier` | Allow-listed command runner, parsers | `verifier/*` |
| `analytics` | Aggregates and redacted export preview | `analytics/*` |
| `store` | SQLite bootstrap and persistence helpers | `store/*` |
| `secrets` | Keyring/encrypted keystore | `secrets/store.py` |
| `tasks` | Task intake and orchestration API models | `tasks/api.py` |
| `cli` | Managed service, doctor, keys, hub, reset | `cli/main.py` |
| `project` | Profiles, ignore rules, project detection | `project/profile.py` |
| `uploads` | Text extraction and caps | `uploads/*` |

## 3. Frontend modules

| Surface | Status | Notes |
|---|---|---|
| Studio SPA (`web/studio`) | Implemented | Vanilla ES modules, hash routes, SSE live updates, themes |
| React app (`apps/web`) | Implemented locally | Vite + React + TS + Tailwind; shell, onboarding, quota/router, models, mission/planner, session workspace, memory, workflows/insights, extensions; all documented routes service-backed; unused `ComingSoonPage.tsx` removed |
| Shared contracts (`packages/contracts`) | Implemented | Typed API, agent, memory, workflow, and workspace contracts shared by both frontends/SDK |
| Shared tokens (`packages/shared`) | Implemented | Six themes, six accents, density/motion, Obsidian default, formatters |
| SDK (`packages/sdk`) | Implemented | Cookie/CSRF client, typed API methods, SSE helper |
| VS Code extension | Partial | Gateway client + panel |
| Tauri desktop | Partial | Loads bundled Studio/Data Hub resources |

## 4. Target additions and remaining gaps

- Dedicated repository/application-services layer; remaining `/api/v1` mutations and physical entity cutover (run creation and approval decisions with `Idempotency-Key` are implemented).
- Physical cutover from legacy `tasks` reads to `runs`/`conversations`/`messages` without
  duplicate writes.
- Provider-backed embedding adapters and live provider/availability validation.
- Verified OS/container execution isolation, deployment automation, and platform release packaging.
- Persistence for remaining process-local controls (Studio controls/actions now persist in SQLite; circuit-breaker state still resets on restart).

Already implemented locally: persistent approvals/audit records, scoped memory/index/workflows,
typed façade with bounded idempotent mutations, persisted Studio controls, and guarded workspace/Git tools. See `current-state.md` and `target-state.md`.

## 5. Dependency rules

1. `gateway` may depend on core modules; core must not import `gateway`.
2. `providers` is the only place that performs outbound model HTTP (plus `catalog`, `data_hub`,
   `index/embed.py` per `AGENTS.md`).
3. `verifier` is the only place that spawns commands.
4. `auth`/`secrets` are the only components that touch credentials.
5. UI consumes typed contracts; no business rules in the frontend.
