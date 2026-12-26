# PART 07 — Day 7: Deadline Planner, Forecasting, Cost Gate, Privacy

## 0. Snapshot
- **Goal:** the differentiator day. Ops plans a task against a deadline and the quota map, predicts exhaustion, asks before spending, and protects private code.
- **You will have:** deadline planner with ETA + confidence + re-planning, exhaustion forecast, success calibration, free/paid consent gate with daily cap, privacy filter and `ops/private`, savings report.
- **Experience:** more math, fewer integrations. Keep every formula in code comments and tests. If an estimate is guesswork, label it "estimate" in the UI.
- **Business track:** mid-sprint checkpoint. Write a one-page progress note and send it to a mentor/faculty for feedback (opens doors for incubation/funding).

## 1. Your inputs (`inputs/day07_inputs.md`)
| Input | Where | How | When |
|---|---|---|---|
| 3 deadline scenarios | your real work | task text + deadline + available quota | 08:30 |
| Daily paid cap | you | default 0 (free only); optional small cap for demos | 09:00 |
| Private projects | you | paths that must never go to training-risk endpoints | 09:00 |
| Provider "trains on prompts" notes | provider terms pages | yes/no/unknown + URL + date | 09:30 |

## 2. Tasks

### T-7.1 Step estimation
```
Implement planner/estimate.py: estimate tokens and seconds per step from (a) heuristics by
task_type and file sizes, (b) history in steps table (median by task_type x model), (c)
a safety multiplier that shrinks as history grows. Return distributions (p50, p90).
```

### T-7.2 Scheduler and ETA
```
Implement planner/deadline.py per OPS_PROMPT_PLAN Appendix A.4: feasible_models per step
(including "wait until reset"), choose min finish time then risk then cost, consume quota
in a simulated state, produce Plan(schedule, eta_p50, eta_p90, confidence, risks,
needs_paid). Re-plan after each completed step using actuals. Unit tests for: enough quota,
tight quota, reset before deadline, impossible deadline (offer options: reduce scope, use
local model, wait, ask for paid consent).
```

### T-7.3 Exhaustion forecast
```
Implement quota/forecast.py: exponential smoothing of request rate by provider; predict
p50/p90 time-to-exhaustion for daily limits and the probability of hitting the limit before
reset. Backtest on replayed usage traces; report MAE and calibration. Expose
/v1/ops/forecast and `ops forecast`.
```

### T-7.4 Calibration plots
`eval/analysis/calibration.py`: Brier score + reliability diagram for success predictions per task_type; isotonic/Platt before/after; save PNG + CSV.

### T-7.5 Cost gate
```
Implement gate/cost_gate.py: modes free_only | ask_before_paid | paid_allowed; cost estimate
from price table x predicted tokens; consent stored per session with expiry; daily cap
enforced across sessions; refuse silently-changing modes mid-run. API for dashboard:
GET /v1/ops/gate, POST /v1/ops/gate/consent. Tests: paid never called in free_only.
```

### T-7.6 Privacy filter and `ops/private`
```
Implement gate/privacy.py: provider/model flag trains_on_prompts {yes,no,unknown,feedback};
private sessions allow only local or {no} providers; unknown/feedback are treated as unsafe;
`ops/private` virtual model = local only. Project-level default from ops.project.yaml.
Show a banner whenever a free/stealth model is used for non-private work.
```

### T-7.7 Savings and explanation report
```
Implement `ops report --days 7`: calls and tokens avoided vs a counterfactual single-model
baseline (documented method), switches, escalations, time saved, top switch reasons,
forecast accuracy so far. Mark estimates and limits clearly.
```

### T-7.8 Planner UX contract
Define the JSON the web/desktop apps will render tomorrow: plan table, ETA bar with confidence, risk chips, "approve paid step" prompt, "at risk" options. Save in `SPEC.md` (Apps section) and `docs/api/plan.md`.

## 3. Acceptance
- [ ] `ops plan "<task>" --deadline "<time>"` prints schedule, ETA p50/p90, confidence
- [ ] Impossible deadlines produce options instead of silence
- [ ] Forecast backtest report generated (MAE + calibration)
- [ ] Paid models never called in `free_only`; spend cap enforced
- [ ] Private session never reaches unknown/feedback/yes endpoints (test)
- [ ] Savings report produced from recorded traces

## 4. Time budget
Estimation 1.5h · planner 2.5h · forecast+calibration 2h · gate 1.5h · privacy 1h · report/contract 1h · ritual 0.5h.

## 5. Cut rules and risks
- Cut order: calibration plots → savings report extras → per-provider smoothing (use one global rate).
- Never cut: planner basics, gate, privacy filter.
- Risk: over-promising ETA. Always show confidence and "estimate".

## 6. Handoff to Day 8
Fill `inputs/day08_inputs.md`: brand colours/logo text, 6 screens you want (Onboarding, Dashboard, Task, Plan, Providers/Keys, Settings), and 3 user stories to test the UI.
