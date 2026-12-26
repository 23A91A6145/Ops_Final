# PART 05 — Day 5: Router, Classifier, Cascade, Verifier

## 0. Snapshot
- **Goal:** Ops chooses a model per step using constraints, task type, quota pressure, priors, preferences and learned success; it escalates on failure and learns from test results.
- **You will have:** hard-constraint filter, scoring function, Thompson-sampling bandit, rule + embedding classifier, cascade L0–L3, sandboxed verifier runner, decisions/explain records, `ops explain`.
- **Experience:** the "brain" day. You will tune weights; keep each knob in config and log every decision. Do not hand-tune on a single run; use seeded simulations.
- **Business track:** start your results notebook (`eval/notebooks/`). Every simulation you run today can become a chart in the deck.

## 1. Your inputs (`inputs/day05_inputs.md`)
| Input | Where | How | When |
|---|---|---|---|
| 20 labelled prompts | your history | `text | type` lines | 08:30 |
| Routing preferences | you | e.g. architecture → strongest; boilerplate → local; private → local only | 09:00 |
| Weight starting values | defaults from plan | prior 0.2, fit 0.3, quota 0.2, latency 0.1, cost 0.1, pref 0.1 | 09:00 |
| Verifier commands for 3 sample projects | project profiles | test/lint/build lines | 09:00 |

## 2. Tasks

### T-5.1 Hard constraints
```
Implement router/policy.py: filter candidates by enabled, privacy (private session =>
local or no-training only), quota can_serve, supports_tools if tools requested,
context window fits after compaction, cost gate mode (free_only excludes paid), user pin.
Return (kept, dropped_with_reasons). Tests: every dropped model has a reason string.
```

### T-5.2 Classifier
```
Implement router/classifier.py: stage 1 rules (keywords + file types + tool context),
stage 2 embedding nearest-prototype using index/embed.py. Output task_type
{debug, refactor, boilerplate, tests, docs, architecture, ui, devops, data, other} and
confidence. Evaluate on the 20 labelled prompts (report accuracy and confusion matrix).
```

### T-5.3 Scoring
```
Implement router/scoring.py per OPS_PROMPT_PLAN Appendix A.2 including expiry urgency and
quota pressure. All weights in config. Return per-term contributions for explanations.
```

### T-5.4 Bandit and logistic success model
```
Implement router/bandit.py (Thompson sampling Beta per task_type x model, priors as
pseudo-counts, update on verifier outcome) and router/predict.py (logistic regression
for P(success) with calibration via isotonic/Platt on held-out data). Deterministic with
seeds. Persist stats to bandit_stats. Simulation test: 3 mock models (q=0.3/0.6/0.9),
1,000 tasks; the bandit must converge to the best per type; record regret.
```

### T-5.5 Verifier runner
```
Implement verifier/runner.py and parsers.py per OPS_PROMPT_PLAN Day 6: allow-listed
executables, timeout, working-dir confinement, scrubbed env, output cap, parsers for
pytest/jest/ruff/eslint/tsc. Return VerifierResult(passed, failed, errors, summary,
raw_tail). Never run commands from uploaded files. Tests for timeouts and escapes.
```

### T-5.6 Cascade and escalation
```
Implement router/cascade.py: levels L0 local/small -> L1 free mid -> L2 strongest free ->
L3 paid (only if gate allows and user consented). Eligible step types for L0 first:
boilerplate, tests, docs, rename, format. Escalate on verifier failure x2, parse failure x2,
empty/garbled output, or low predicted success. Log each escalation to steps table.
```

### T-5.7 Explain records and CLI
```
Implement router/explain.py: JSON + plain-language reason ("chose X because: free,
quota 70% left, resets in 3h, best test pass-rate for 'tests' steps; dropped Y:
rate-limited until 14:05"). `ops explain --last|--session <id>`; dashboard-ready API
GET /v1/ops/decisions.
```

### T-5.8 Wire into gateway
Replace Day 2's naive fallback with router decisions; `x-ops-reason` header now carries the short reason.

## 3. Acceptance
- [ ] Simulation shows bandit beating round-robin and fixed-order fallback on tasks-per-quota (record numbers and seeds)
- [ ] Classifier accuracy reported on your 20 prompts
- [ ] Verifier handles pass, fail, timeout, missing tool, giant output
- [ ] Every routed request has a stored decision and readable explanation
- [ ] OpenCode through `ops/auto` shows different models used for different steps

## 4. Time budget
Policy 1h · classifier 1.5h · scoring 1h · bandit/predict 2h · verifier 1.5h · cascade 1h · explain/wire 1h · ritual 0.5h.

## 5. Cut rules and risks
- Cut order: logistic predictor (keep bandit) → embedding stage (keep rules) → L3 paid.
- Never cut: hard constraints, verifier, explain records.
- Risk: over-tuning to mocks. Keep real-provider smoke tests in the loop.

## 6. Handoff to Day 6
Fill `inputs/day06_inputs.md`: 10 real captured agent conversations with tool calls (sanitised) from OpenCode/Cline for handoff tests.
