# PART_07 deadline scheduling research

Date: 2026-12-01. Scope: scheduling, ETA confidence, and re-planning for Ops. Offline/mock-only; no live provider calls.

## Verified sources

| Source | URL | Use |
|---|---|---|
| Python `statistics.median` | https://docs.python.org/3.12/library/statistics.html#statistics.median | Robust history baseline for step seconds and tokens. |
| Python `datetime` timezone handling | https://docs.python.org/3.12/library/datetime.html | ISO deadlines and UTC reset timestamps. |
| FastAPI request bodies | https://fastapi.tiangolo.com/tutorial/body/ | `POST /v1/ops/plan` JSON contract. |
| EDF scheduling overview | https://en.wikipedia.org/wiki/Earliest_deadline_first_scheduling | Earliest-finish-first heuristic for one task's step queue. |
| OpenRouter rate limits | https://openrouter.ai/docs/api/reference/limits | Reset windows and failed-attempt accounting. |
| Gemini rate limits | https://ai.google.dev/gemini-api/docs/rate-limits | Per-project RPD reset at midnight Pacific. |

Local anchors: `plan/PART_07.md:19-34`; `plan/OPS_PROMPT_PLAN.md` Appendix A.4; `src/ops/planner/estimate.py`; `src/ops/planner/deadline.py`; `docs/research/provider_limits.md`.

## Decisions

1. Estimate each step from three sources in order: keyword/task-type priors, file-size heuristics, then median history for `task_type x model`.
2. Shrink the safety multiplier as samples accrue so cold starts stay conservative without freezing estimates forever. The implemented floor is `1.05`.
3. Return distributions, never point values: `p50`, `p90`, seconds, tokens, confidence, and `is_estimate=True`.
4. Build feasible options per step from current quota, wait-until-reset, free/paid policy, consent, and privacy.
5. Choose the option with minimum finish time, then lower risk, then lower cost, then stable model id. This is a single-task EDF variant, not a general OS scheduler.
6. Consume quota in a simulated state while planning. Waiting clears simulated request/token counters at `reset_at`.
7. After a completed step, re-plan from actual seconds/tokens. If actual duration exceeds `drift_threshold x p50`, widen remaining p90 and add an `estimate_drift` risk.

## Formulas implemented

- `duration = step.seconds_p50 + latency_ms / 1000`
- `wait = max(0, reset_at - current_time)` when no capacity is available now
- `finish = start + duration`
- `eta_p50 = finish of the last scheduled step`
- `eta_p90 = eta_p50 + sum(step.seconds_p90 - step.seconds_p50)`
- `paid_budget_left = max(0, daily_paid_cap_usd - spent_today_usd)`
- `confidence` starts at `0.85`, then subtracts for low-confidence estimates, waiting, paid steps, missed p50/p90, and long schedules; it is clamped to `[0.05, 0.95]`.

## Infeasible deadlines

Ops never fails silently. It returns four concrete options:

1. Reduce scope to the steps that fit the deadline.
2. Use a local model so no quota is consumed.
3. Wait for the next quota reset.
4. Ask for paid consent for a faster model.

The UI must render these as actionable chips and must show p50/p90 with an explicit `estimate` label.

## Limitations

- No live provider latency or quota data was used; all numbers come from fixtures and heuristics.
- Planning assumes steps run sequentially. Parallelism is future work.
- Wait-for-reset assumes the rule's `next_reset` is authoritative; rolling windows need a later refinement.
- Confidence is a heuristic score, not a calibrated probability. Calibration research applies to success prediction, not ETA confidence.
