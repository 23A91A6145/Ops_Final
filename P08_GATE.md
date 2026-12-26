# P08 review gate

> **Post-gate note (2026-12-20):** Original gate evidence and limitations below are the 2026-12-18 snapshot. The React `/models`, `/planner`, `/insights`, and `/extensions` routes have since been implemented locally (2026-12-20); classic Studio remains the fallback and full parity is not claimed.

- **Date:** 2026-12-18
- **Scope:** Router resilience, explain evidence, and Router Lab (latest prompt label P10 → existing roadmap P08)
- **Result:** **ACCEPTED locally** (2026-12-18). P09 may begin only after explicit acknowledgment.
- **Release state:** No commit, tag, push, deploy, or published artifact was created.

## Gate evidence

| Check | Command | Result |
|---|---|---|
| Python tests | `.venv/bin/pytest -o addopts="" -q` | **335 passed** |
| P08 tests | `.venv/bin/pytest -o addopts="" -q tests/unit/test_p08_router.py` | **9 passed** |
| Python lint | `.venv/bin/ruff check .` | pass |
| Python format | `.venv/bin/ruff format --check .` | pass (398 files formatted) |
| Python types | `.venv/bin/mypy src/ops` | pass (127 source files) |
| Web types | `npm run typecheck` | pass |
| Web lint | `npm run lint` | pass |
| Web tests | `npm run test` | **25 passed** (5 files) |
| Web build | `npm run build:web` | pass |
| Browser/a11y smoke | `npm run test:a11y` with mock gateway on `127.0.0.1:8787` | **46 page/width combos**, 0 axe violations, 0 horizontal overflow |
| Legacy Studio | `node --test web/studio/tests/*.test.js` | **28 passed** |
| VS Code extension | `(cd extensions/vscode && npm test)` | **6 passed** |
| Docs site | `.venv/bin/python scripts/build_docs_site.py` | 34 pages built |
| Dependency audit | `npm audit --omit=dev --audit-level=high` | **0 vulnerabilities** |

Axe/overflow report: `build/a11y/report.json`.

## Implemented

- **Bounded retry and backoff** (`src/ops/router/resilience.py`,
  `src/ops/agents/model.py`, `src/ops/gateway/routes.py`): `max_retries` default 2 (max 5),
  exponential `backoff_delay` with `retry_backoff_seconds` (0.25) and
  `retry_backoff_max_seconds` (2.0). Server/timeout failures retry the same candidate up to the
  limit; rate-limit and quota failures honor `Retry-After` when safe (`tracker.block`) and
  otherwise switch candidates. A response with `retry_after` is not blindly retried.
- **Per-model circuit breaker** (`resilience.py`, wired in `GatewayState` and routes):
  `circuit_failure_threshold` (default 3, max 20) and `circuit_cooldown_seconds` (30.0). Open
  circuits are skipped without network calls, report `f"{model}:circuit_open"` in switch reasons,
  and return a 503 `"all candidates circuit-open"` style error only when no candidate remains.
  After cooldown a single success closes the circuit; another failure reopens it.
- **Explain evidence**: `DecisionLog.record` persists `attempts` and `retries`; chat and stream
  payloads expose them; replies carry `ChatResponse.attempts`/`retries`. Streaming performs
  retries/switches only before the first chunk; failures after streaming starts remain an error
  chunk and close the stream.
- **Measured Router Lab API** (`src/ops/router/lab.py`, `routes.py`):
  - `POST /v1/ops/studio/router/compare` (CSRF-guarded): requires `task` (max 2000 chars), accepts
    up to `router.lab_max_models` (default 4, max 8) model ids, and records measured latency,
    token counts, configured-price cost, and an output SHA-256 prefix. Prompt text, completions,
    and keys are never stored; task text is represented by `task_sha256` and `task_chars`.
  - Candidates are blocked without a network call when the provider is disabled, paid in
    `free_only`, remote in `local_only`, or circuit-open. Failures update circuits/tracker blocks
    consistently.
  - `GET /v1/ops/studio/router/lab` returns recent comparisons and circuit snapshots (session
    required).
  - Output entries are labelled `measured: true`, `is_estimate: false`; blocked rows use
    `measured: false`.
- **Dashboard integration**: `/v1/ops/studio/dashboard` includes `circuits` and recent `lab`
  comparisons alongside existing quota, forecast, and decision data.
- **UI**:
  - React `/quota` (`apps/web/src/pages/QuotaPage.tsx`): tracked limits, reset windows, labelled
    forecasts, mode/cap summary, and error/empty states.
  - React `/router` (`apps/web/src/pages/RouterPage.tsx`): measured comparison form, result table,
    comparison history, circuit table, and recent decisions with attempts/retries.
  - Contracts/SDK: new types and `API_PATHS` entries plus `OpsClient.compareModels()` and
    `OpsClient.routerLab()`.
  - Classic Studio (`web/studio/views.js`, `app.js`, `state.js`): measured comparison panel,
    result table, recent comparisons, circuit panel, and attempt/retry chips in decision cards.
- **Config**: `StorageConfig.router_lab` (`.ops/router_lab.jsonl`) and new `RouterConfig` fields
  in `ops.yaml.example`; test fixture redirects the lab file into `tmp_path`.

## Verified invariants

- Backoff is bounded for both exponential and `Retry-After` paths.
- Circuit opens at the threshold, blocks routed candidates during cooldown, and recovers after
  cooldown.
- Server errors retry the same candidate with bounded backoff (`attempts: 3`, `retries: 2` in the
  gateway test) and expose attempts/retries in decision records.
- Rate-limit errors honor `Retry-After` or switch candidates instead of looping.
- Streaming retries before the first chunk (no partial duplicate output).
- Router Lab comparison records evidence without prompt text; `free_only` blocks paid models;
  disabled/local-only/circuit-open blocks are reported as blocked.
- Randomized paid/private invariants: private tasks never route to feedback/paid providers and
  `free_only` never selects paid models.

## Docs updated

`docs/guides/free-vs-paid.md` (mode names and semantics), `docs/guides/gateway.md`,
`docs/guides/studio.md`, `docs/api/reference.md`, `docs/product/{feature-matrix,route-parity,roadmap,user-stories}.md`,
`PROJECT_STATUS.md`, `REMAINING_WORK.md`, `CURRENT_STATE_AUDIT.md`, and `docs/progress/*`.

## Limitations

- Live external provider comparisons were not run; tests use the mock provider and fixture
  transports. No real-world benchmark or savings claim is made from them.
- Circuit breaker state is in memory and resets on gateway restart.
- Measured Router Lab comparisons record one tiny gateway run per model, not a statistical
  benchmark suite; cost uses configured model prices.
- React `/mission`, `/models`, `/planner`, `/insights`, and `/extensions` remain coming-soon stubs;
  full route parity is not claimed.
