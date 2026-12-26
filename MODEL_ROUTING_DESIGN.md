# Model Routing Design

- **Date:** 2026-12-21
- **Scope:** Implemented routing/optimizer behavior in `src/ops/router/*` and gateway quota/routing integration.

## 1. Objective

Route coding-agent requests across available models by combining explicit policy filters with task-aware quality signals, quota/expiry pressure, resilience state, local priors, and online learning — while producing an explainable decision for every request. The defaults are conservative (`free_only: true`, `local_only: true`, paid consent required), and private requests fail closed.

## 2. Request flow

```mermaid
flowchart LR
  R["Chat/agent request\nmodel=auto|private|cheap|fast|ops/*|pinned"] --> C["Task classifier\nclassify_task"]
  R --> P["Policy filter\nfilter_candidates"]
  P -->|drops + reasons| E["Explain record"]
  P --> S["Scoring\nbase_score + adjustments"]
  S --> B["Priors / Thompson bandit / success predictor"]
  B --> D["Selected candidate"]
  D --> X["Execute via provider adapter"]
  X --> Q["Quota/resilience update"]
  Q --> E
  E --> L[".ops/explain.jsonl + API/Studio decisions"]
  X -->|failure| F["Resilience/backoff/cascade"]
```

## 3. Virtual models and pins

- Virtual aliases: `auto`, `private`, `cheap`, `fast`, and any `ops/*` (matched by short alias).
- A non-virtual requested model acts as a pin; explicit `ops.pin`/`pinned_model` also pins.
- `short_alias(model)` strips a provider prefix (`provider/model` → `model`).
- `private`/`private_session` sets private mode; `allow_paid`/`paid_consent` permits paid candidates only when mode allows it.
- `preferences` in `ops` can bias scoring; no hidden provider override bypasses policy.

## 4. Policy filtering (`router/policy.py`)

Candidates come from enabled providers plus catalog models. A candidate is **dropped with a reason** when:

- provider is not enabled/configured;
- `mode.local_only` excludes a non-local provider (local = mock/ollama or loopback base URL);
- `mode.free_only` excludes non-free models;
- paid model without required consent;
- privacy gate blocks feedback/no-training mismatch, or private session has no local/no-training model;
- request requires tools and model/provider does not declare `tools`;
- known context window is too small; unknown window is treated conservatively;
- user pin excludes the model;
- quota tracker/circuit breaker says it cannot serve (cool-down/expiry/exhaustion).

No candidate → clear `ProviderError` (`invalid`) with block reasons; it never falls back to an uncleared paid/remote model.

## 5. Scoring and learning signals

- **Base score:** quality × 2, + free bonus, + tools bonus; aliases reshape preference (`fast` = 1000 − latency ms, `cheap` = free bonus/paid penalty, `private` = local bonus, others quality/availability).
- **Priors:** benchmark-derived values (`cred_recency_quality_v1`) only tie-break near-equal base scores within `tie_epsilon` (`priors_enabled`, `max_score_effect`), preventing priors from overriding strong quality gaps.
- **Quota pressure & expiry urgency:** penalize candidates near request limits/reset or expiring quota windows; favors usable remaining quota before reset.
- **Cost/latency normalization:** normalized latency vs reference and cost penalty for non-free models; preference bonuses.
- **Thompson bandit:** deterministic seeded Beta sampling per `task_type|model`, initialized from priors/default success; updated with success/failure outcomes.
- **Success predictor:** logistic-calibrated model (`logistic_platt_v1`, 68 hash/numeric features) trained from outcome records; used as a probability signal, not certainty.
- **Cascade/resilience:** bounded retry/backoff and per-provider/model circuit breaker; `cascade.plan_cascade` plans escalation/local options.
- **Explain record:** selected candidate, scores/terms/reasons, dropped candidates with reasons, quota/routing context persisted to `.ops/explain.jsonl` and exposed in decisions/Studio.

## 6. Task classification

`classify_task` maps request text/signals to task types (debug, refactor, boilerplate, tests, docs, architecture, ui, devops, data, test_fix, code_edit, analysis, documentation, planning, unknown) used for priors/bandit/predictor features and reporting.

## 7. Quota and privacy interaction

- `QuotaTracker`/limit registry drive availability, resets, expiry, and usage estimates; limits come from `limits.yaml` and are never hardcoded in adapters.
- Privacy gate and `free_only`/`local_only` defaults prevent private content going to training/feedback-capable or paid providers unless explicitly permitted.
- Local only = mock/ollama or loopback `base_url`; private mode fails closed when no local model exists.

## 7.1 Optimizer API, SDK, and UI

- `POST /v1/ops/optimizer/classify` — classify a task (category, task type, complexity, confidence, requirements, token estimates).
- `POST /v1/ops/optimizer/match` — classify and match candidate models against requirements/modalities/context.
- `POST /v1/ops/optimizer/score` — score matched models with component breakdowns.
- `POST /v1/ops/optimizer/route` — select a model under a policy (`auto`, `manual`, `balanced`, `best_quality`, `cost_efficient`, `low_latency`, `coding_specialist`, `local_preference`, `provider_preference`, `budget_restricted`), with hard-requirement fallback, decision explanation, and cost/latency estimates. `manual` honours `preferred_model` only when it is eligible. With `execute: true` the route runs the selected candidate through `_chat_with_resilience` (retries/backoff/circuit breaker/concurrency admission), supports `preferred_model`, `model_ids`, `messages`, `max_tokens`, `session_id`, `allow_fallback`, and `max_fallback_attempts`, and records execution attempts, retries, switches, failures, and content in the decision explain record. `allow_fallback: false` restricts execution to the selected route (no silent switch on failure); otherwise execution is capped to the first `1 + max_fallback_attempts` candidates. Attempt and retry counts come from the bounded resilience path, and exhausted execution raises a `server_error` (502).
- `GET /v1/ops/optimizer/decisions` — read recent routing decisions (filters: `limit`, `session_id`, `request_id`), including execution metadata.
- `POST /v1/ops/optimizer/evaluate` (alias `POST /v1/ops/optimizer/evaluations`) — run and persist a deterministic mock benchmark evaluation (CSRF protected; `developer` role required once auth users exist). `live: true` is rejected with `400 live_evaluation_unsupported`; there is no live-provider evaluation path in this build.
- `GET /v1/ops/optimizer/evaluations` — paginated/filterable evaluation history (`limit`, `offset`, `status`, `task_type`) scoped to the signed-in workspace. Each record includes `benchmark_version` (`benchmarks-v1`), model list, summary, status, error, timestamps, and `result_count`; storage uses SQLite tables `optimizer_evaluations` and `optimizer_evaluation_results` in `.ops/ops.db`, created idempotently by `EvaluationStore` and versioned by Alembic revision `0003_optimizer_evaluations` (its downgrade is a data-preserving no-op).
- `GET /v1/ops/optimizer/evaluations/{eval_id}` — evaluation metadata; `GET /v1/ops/optimizer/evaluations/{eval_id}/results` — paginated per-case results (correctness, success, tool success, latency, cost, error, output hash; no prompt/completion text). Missing/wrong-workspace evaluations return `404 not_found`.
- `GET /v1/ops/providers/{name}/health` (config check, optional `?live=true`) and `POST /v1/ops/providers/{name}/models/{model:path}/preference` manage provider/model state.
- Contracts/SDK expose typed optimizer methods (`optimizerClassify`, `optimizerMatch`, `optimizerScore`, `optimizerRoute`, `optimizerDecisions`, `optimizerEvaluate`, `optimizerEvaluations`, `optimizerEvaluation`, `optimizerEvaluationResults`); `apps/web/src/pages/RouterPage.tsx` submits task + policy + preferred model in dry-run or execute mode, renders selected route/classification/explanation/eligible scores/estimated cost+latency/execution details/fallback failures, lists routing history with attempts/retries/switches, and runs/displays persisted mock evaluation history and per-case results.

## 8. Verification and honest limits

- Local tests cover classifier, policy filtering, scoring, priors, bandit, predictor, cascade/resilience, explain, lab, optimizer routing/evaluation persistence, and router routes (`test_part05_optimizer.py`, `test_optimizer_migration.py`); lifecycle acceptance exercises plan/agent/quota flows with mock/local stub.
- Benchmarks are **synthetic/replay** only. The router does **not** claim to beat the best single model on real workloads; live calibration requires user-supplied provider outcomes and keys.
- No production load/latency evidence (Phase 9 **NOT STARTED**); stale `limits.yaml` dates must be refreshed before relying on quota predictions.

## 9. Open design questions

- Whether to add cost-aware cascade across paid providers once paid consent policy is reviewed.
- How much real outcome data is needed before enabling priors/predictor influence beyond tie-breaks.
- Whether the product UI should expose explain terms/dropped reasons for every decision (currently APIs/Studio/Router Lab surface them).
