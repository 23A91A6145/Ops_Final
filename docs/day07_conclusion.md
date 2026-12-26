# Day 07 conclusion — Deadline planner, forecast, gates, and savings

Ops now answers a harder question than “which model is free?”: **can this task finish by my deadline, under my quota, privacy, and spend limits?** The deadline planner, exhaustion forecast, cost gate, privacy gate, and savings report are implemented locally with mock/offline tests.

## What works

- `ops plan "<task>" --deadline "2h"` prints a step schedule, p50/p90 ETA, confidence, risks, and whether a paid step is needed.
- Impossible deadlines return four concrete options: reduce scope, use a local model, wait for reset, or ask for paid consent.
- Step estimates combine task-type priors, file sizes, and median history; estimates shrink their safety multiplier as real samples arrive.
- `ops forecast` and `GET /v1/ops/forecast` smooth observed request rates, estimate time-to-exhaustion, and expose a backtest report with MAE and calibration error.
- `ops gate status|consent|estimate` enforces `free_only`, per-session consent TTL, and a persistent daily cap across sessions. Mode changes during an active run are refused.
- `ops private` and `GET /v1/ops/private` show provider training policies and classify paths. Private sessions only allow local models or providers sourced as `trains_on_prompts=no`.
- `ops report --days 7` compares recorded routing decisions against a documented single-model counterfactual and marks every result as an estimate.

## Evidence

- Three synthetic deadline scenarios from `inputs/day07_inputs.md`: comfortable, tight, and intentionally impossible.
- All ETA, forecast, consent, cap, privacy, report, CLI, and gateway behaviour is covered by offline tests.
- Calibration analysis writes Brier score, ECE, reliability CSV, and PNG; Platt scaling is implemented, isotonic is deferred.
- No live provider, account, API key, or network call was used.

## Honest limitations

- ETAs are heuristic until real execution histories exist. Confidence is a transparent score, not a calibrated probability.
- Token forecasts currently reuse the request-rate proxy; they need token-specific smoothing.
- Provider training notes are mostly `unknown` until sourced terms are supplied.
- Savings are counterfactual estimates, not billing records.
- Real deadline scenarios, private paths, and a daily paid cap remain user inputs.

## Progress note for mentor/faculty feedback

The product has moved from a routing demo to a constraint-aware control layer. The main design bet is that honesty beats optimism: every number is labelled, cold starts are visible, impossible plans produce options, paid spend requires consent, and private work fails closed. Feedback sought: does the PLAN screen contract surface the right decisions quickly, and is the impossible-deadline option set persuasive to a first-time user?

## Next

Day 8 builds the web Studio around these contracts: onboarding, live dashboard, task/plan views, provider/key management, settings, and savings reports. Success is a five-minute onboarding plus mock task with no key exposure.
