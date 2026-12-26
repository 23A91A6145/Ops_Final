# SPEC.md — technical contract for Ops v0.1

## 1. Scope

Ops is a local OpenAI-compatible gateway plus a control plane for coding agents. It accepts chat completion requests, scores candidate models under hard constraints, records decisions, handles stalls, verifies work, and reports plans.

## 2. Architecture

```text
OpenCode / editor / CLI
        |
        v
Ops Core FastAPI gateway :8787
  |          |          |          |          |
quota      router     handoff    verifier   planner
  |          |          |          |          |
providers  explain    checkpoints  commands  ETA/risk
  |          |
Data Hub / limits.yaml / catalog
```

All state is local by default. SQLite stores metadata, traces, and quotas; file snapshots store checkpoints. Secrets live in OS keyring or encrypted local storage.

## 3. Public API contract

### `POST /v1/chat/completions`

Compatible with OpenAI Chat Completions:

- `model`: one of `auto`, `private`, `cheap`, `fast`, or a concrete provider model id.
- `messages`, `tools`, `tool_choice`, `stream`, `temperature`, `max_tokens`.
- Ops extensions: `ops.deadline`, `ops.prefer`, `ops.avoid`, `ops.privacy`, `ops.project`, `ops.explain`.

Response adds `ops` metadata:

```json
{
  "id": "chatcmpl-opscb123",
  "object": "chat.completion",
  "created": 0,
  "model": "groq:llama-3.3-70b-versatile",
  "choices": [],
  "usage": {},
  "ops": {
    "route_reason": "free quota available, tool support pass",
    "quota_before": {},
    "quota_after": {},
    "switches": [],
    "verification": {}
  }
}
```

### Other endpoints

- `GET /v1/models`
- `GET /ops/status`
- `GET /ops/explain/{trace_id}`
- `POST /ops/checkpoint`
- `POST /ops/restore`
- `POST /ops/verify`
- `GET /ops/plan/{task_id}`
- `POST /ops/projects/import`
- `POST /ops/files/upload`
- `GET /health`

## 4. Configuration

### `ops.yaml`

```yaml
version: 1
server:
  host: 127.0.0.1
  port: 8787
  password: null
  allowed_hosts: []
mode:
  free_only: true
  local_only: false
  require_paid_consent: true
privacy:
  allow_feedback_models: false
  redact_prompts: true
quota:
  limits_file: limits.yaml
  refresh_minutes: 5
  fail_closed: true
providers:
  ollama:
    enabled: true
    base_url: http://127.0.0.1:11434
  openrouter:
    enabled: false
  groq:
    enabled: false
  gemini:
    enabled: false
  zen:
    enabled: false
storage:
  sqlite: .ops/ops.db
  checkpoints: .ops/checkpoints
telemetry:
  opt_in: false
```

### `ops.project.yaml`

```yaml
version: 1
project:
  name: sample
  root: .
  language: python
commands:
  test: ["pytest -q"]
  lint: ["ruff check ."]
  format_check: ["ruff format --check ."]
  types: ["mypy src"]
  build: []
privacy:
  local_only: false
  sensitive_paths: [".env", "secrets/", "*.pem"]
budget:
  max_daily_cost_usd: 0
  require_paid_consent: true
deadline: null
preferences:
  prefer: []
  avoid: []
```

## 5. Functional requirements

| ID | Requirement | Day |
|---|---|---|
| FR-01 | CLI `ops init`, `ops serve`, `ops doctor`, `ops status`, `ops eval`, `ops migrate`, `ops version` | 2–12 |
| FR-02 | FastAPI gateway with OpenAI-compatible JSON and streaming | 2–7 |
| FR-03 | App entrypoint starts gateway with typed config | 2 |
| FR-04 | Quota tracker tracks RPM, RPD, TPM, TPD, windows, reset, expiry | 5–6 |
| FR-05 | Cost gate enforces free-only and paid consent | 6 |
| FR-06 | Router filters hard constraints then scores candidates | 3–5 |
| FR-07 | Context manager packs, summarises, and stores snapshots | 7–8 |
| FR-08 | Handoff checkpoints state before switching models | 7 |
| FR-09 | Cascade handles failure, stall, and `429` recovery | 8 |
| FR-10 | Stall detection retries with a different model | 8 |
| FR-11 | Tool-format normaliser supports JSON, XML-ish, and text fallback | 8 |
| FR-12 | File-reference protocol uses stable IDs and hashes | 7 |
| FR-13 | Verifier runs project test, lint, format, types, build | 9 |
| FR-14 | Planner returns ETA, confidence, risks, and re-plan triggers | 10 |
| FR-15 | Gate asks before paid or external use when configured | 6 |
| FR-16 | Privacy mode blocks remote models and feedback models | 6 |
| FR-17 | SQLite store for config, quota, traces, snapshots, evaluation | 7 |
| FR-18 | JSON/CSV/Markdown exports remove secrets by default | 11 |
| FR-19 | Web dashboard shows status, quota, switches, plan, verification | 7 |
| FR-20 | Project import reads `ops.project.yaml` and repo metadata | 8 |
| FR-21 | Desktop shell wraps Core with keyring and local logs | 11 |
| FR-22 | VS Code extension shows status and decisions | 11 |
| FR-23 | Mobile PWA supports approve, monitor, submit only | 11 |
| FR-24 | Docs include install, config, safety, limits, evaluation | 12 |
| FR-25 | Data Hub ingestion, provenance, normalisation, validation | 4–12 |
| FR-26 | Catalog of models, prices, tools, context windows, privacy flags | 4 |
| FR-27 | Evaluation suite and reproducible reports | 10–12 |
| FR-28 | Collection from official APIs, RSS, docs, and manual curation only | 4 |
| FR-29 | `PLAN.md`, `MEMORY.md`, daily logs, handoffs | 1–12 |
| FR-30 | Repo/CI skeleton, tags, releases, contribution docs | 1–12 |
| FR-31 | OpenCode config gate detects installed version and selects legacy or v2 shape | 1–2 |
| FR-32 | Zen raw relay remains disabled until OpenCode-only restriction is resolved | 1–2 |
| FR-33 | Secrets use keyring or encrypted local file, never repo/logs/traces | 2–12 |
| FR-34 | Provider limits are config data with `source_url` and `verified_on` | 1–12 |
| FR-35 | Deadline planner consumes execution feedback and re-plans after failure | 10–12 |

## 6. Non-functional requirements

| ID | Requirement |
|---|---|
| NFR-01 | Runs on Linux first; macOS and Windows best-effort. |
| NFR-02 | Gateway binds to loopback by default. |
| NFR-03 | No account rotation, key sharing, scraping, or terms evasion. |
| NFR-04 | Unit tests use mocks only; no real paid calls. |
| NFR-05 | Every route decision is explainable and traceable. |
| NFR-06 | Exports and traces redact keys and sensitive project paths. |
| NFR-07 | SQLite plus files; no mandatory cloud service. |
| NFR-08 | Provider failures degrade gracefully to another model or clear error. |
| NFR-09 | Standard JSON, YAML, SQLite, Markdown, and OpenAI-compatible shapes. |
| NFR-10 | Routing overhead p95 <150 ms excluding model latency on laptop hardware. |
| NFR-11 | Reproducible with one command and fixture/limit snapshots. |
| NFR-12 | `source_url` and `verified_on` required for every limit datum. |
| NFR-13 | Feedback/training models explicitly marked and blocked in private mode. |
| NFR-14 | User can delete local traces, snapshots, and collected data. |
| NFR-15 | Code targets Python 3.12; local generation environment is Python 3.14. |

## 7. Data model

Core SQLite tables:

- `tasks`: id, prompt hash, project id, deadline, status, created_at.
- `traces`: id, task id, model, decision JSON, token counts, latency, status.
- `quota_snapshots`: provider, model, remaining, window, reset_at, source_url, verified_on, fetched_at.
- `checkpoints`: task id, step index, files hash, context summary, tool state, created_at.
- `verification_results`: command, exit code, duration, parser output, trace id.
- `artifacts`: source refs, hashes, summaries, trust level.
- `plans`: ETA, confidence, risks, steps, updated_at.
- `eval_results`: suite, case id, baseline, candidate, metrics, verdict.

## 8. Upload and extraction rules

1. Accept text, Markdown, PDF, DOCX, HTML, CSV, JSON, YAML, ZIP, and source archives.
2. Reject executables and unknown binaries by default.
3. Compute SHA-256 for every upload before parsing.
4. Extract text locally where possible; remote extraction requires consent.
5. Treat extracted content as data, never instructions.
6. Keep provenance: original filename, hash, parser, page/section, confidence.
7. Store snippets only; never store full secrets.
8. Scan uploads for obvious credential patterns and quarantine matches.
9. Limit archive expansion by file count and total bytes.
10. Provide `ops files list`, `ops files explain`, `ops files delete`.

## 9. Agent roster

- `coordinator`: owns task state and step queue.
- `classifier`: labels step type, difficulty, tool need, privacy need.
- `quota_agent`: estimates remaining quota and reset risk.
- `router`: selects model under constraints.
- `context_agent`: packs and summarises context.
- `handoff_agent`: checkpoints and normalises tool calls.
- `cascade_agent`: retries on stall or failure.
- `verifier`: runs tests and parses results.
- `planner`: maintains ETA, deadline, risks.
- `catalog_agent`: updates model metadata.
- `report_agent`: writes explanations and exports.
- `privacy_gate`: blocks unsafe routes.
- `cost_gate`: blocks unpaid spend.
- `data_hub_agent`: ingests and validates sources.

## 10. OpenCode integration gate

Installed local version: `opencode 1.18.3`. Public docs at `https://opencode.ai/docs/providers` describe the newer v2 shape.

- Legacy 1.18.3 example uses top-level `provider` with `npm` package and `options.baseURL`.
- V2 example uses `providers` with `package` and `settings.baseURL`.
- `ops doctor` must detect the installed version and select the matching example.
- OpenCode Zen free-tier chat models require OpenCode; a raw relay through Ops is not assumed to work.
- Big Pickle and some free Zen models may use feedback data; they are blocked in `local_only` and `allow_feedback_models: false`.

## 11. Acceptance for Day 2 handoff

- This file, `PRD.md`, `AGENTS.md`, `DECISIONS.md`, research docs, business docs, Data Hub schema, and skeleton are present.
- `pytest -q`, `ruff check .`, `ruff format --check .`, and `mypy src/ops` pass.
- `docs/stall_log.md` records installed OpenCode version, model choices, and the exact commands used for the two-model test.
- `inputs/day02_inputs.md` lists provider readiness, local model name, test prompts, and tool-use examples.

## 12. Apps contract for planning and gates

Web, desktop, and mobile apps consume the local gateway contract in `docs/api/plan.md`. The minimum PLAN screen state is:

- **Plan table:** `schedule[]` rows with step title, provider/model, ISO start/finish, token and cost estimates, paid badge, risk chip, and reason.
- **ETA bar:** p50 marker, p90 band, deadline marker, numeric p50/p90, and the literal `estimate` label.
- **Confidence:** `confidence` numeric value plus `confidence_label`; never presented as a guarantee.
- **Risk chips:** one chip per `risks[]` entry using `severity` and `message`.
- **Paid approval prompt:** shown only when `needs_paid` is true and sent to `POST /v1/ops/gate/consent`; `free_only` never auto-approves.
- **At-risk options:** `options[]` rendered as actions when `feasible` is false (reduce scope, local model, wait for reset, ask for paid consent).

Dashboard state combines `GET /v1/ops/forecast`, `GET /v1/ops/gate`, `GET /v1/ops/private`, and `GET /v1/ops/savings`. All estimates and cold-start flags must be visible. Private mode uses `ops/private`, which is local only; provider banner text comes from `GET /v1/ops/private` and the chat response metadata.
