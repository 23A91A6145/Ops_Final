# PART 11 — Day 11: Evaluation, Analytics, Hardening

## 0. Snapshot
- **Goal:** prove it works, find what breaks, and fix the dangerous issues.
- **You will have:** frozen task suite, outcome matrix, replay simulator, baselines, ablations, statistics, analytics dashboard, security audit, chaos tests, performance report, "known limitations" list.
- **Experience:** the most valuable day for credibility. Run experiments with pre-registered settings; report honestly even if Ops does not win everywhere.
- **Business track:** a one-slide "results" figure for the pitch and the abstract numbers for your paper/preprint.

## 1. Your inputs (`inputs/day11_inputs.md`)
| Input | Where | How | When |
|---|---|---|---|
| Model pool (5–8) | Data Hub catalogue | 2 local, 3–4 free hosted, optional 1 paid reference | 08:30 |
| Quota budgets to simulate | you | e.g. 25/50/100/200 requests per day | 08:30 |
| Primary metric + target | team | tasks completed per quota; target relative gain (e.g. +20%) decided BEFORE results | 09:00 |
| Deadline scenarios | Day 7 inputs | 3 realistic ones | 09:00 |

Pre-register: write `eval/PREREGISTRATION.md` (baselines, metrics, budgets, statistics) and commit BEFORE running final experiments.

## 2. Tasks

### T-11.1 Task suite
Use prompt P-08 to author 30–40 tasks (see OPS_PROMPT_PLAN Appendix B), each with hidden tests, timeout, difficulty; add 20–30 tasks from a public benchmark subset if resources allow. Freeze and hash the suite.

### T-11.2 Outcome matrix
```
Implement eval/run_matrix.py: run each model in the pool on each task k times (k=1–3)
through the Ops gateway in single-model pinned mode; record pass/fail, tokens, latency,
errors; resumable; respects quotas (spreads runs across hours); saves raw JSONL.
```
Run it in the background all day; meanwhile continue T-11.3+.

### T-11.3 Replay simulator and baselines
```
Implement eval/replay/sim.py: replay policies over the outcome matrix with configurable
daily quotas, resets, deadlines. Baselines: best-single (pre-registered rule), manual-switch
emulation, fallback-on-429, round-robin, cheapest-first cascade, RouteLLM-style router (or
documented variant), Ops variants (rules, +bandit, +cascade, +handoff cost, full). Seeded.
```

### T-11.4 Statistics and figures
```
Implement eval/analysis/stats.py: bootstrap 95% CIs, paired McNemar (pass/fail), Wilcoxon
(continuous), effect sizes; produce tables (CSV + Markdown) and figures (PNG/SVG): tasks per
quota by budget, time-to-complete incl. waiting, escalations, switching cost, calibration,
ETA error. Every figure caption lists n, dates, budgets.
```

### T-11.5 Live end-to-end comparison (smaller n)
Run 10–20 tasks live: Ops vs fallback-on-429 vs single model, using real free tiers across the day. Record rescues needed, waiting time, and completion before deadline. Note provider limits and dates.

### T-11.6 Analytics in the product
Add dashboard views: success rate by task_type x model, switches over time, quota utilisation, savings, ETA accuracy. Opt-in telemetry export (anonymised, preview before send).

### T-11.7 Security hardening
Run P-06 on every module; add: secret scanning in CI, dependency audit, CSP and security headers, rate limits, upload fuzz tests, verifier escape tests, SSRF tests on provider URLs, authz tests on every `/v1/ops/*` route. Fix all high/medium findings.

### T-11.8 Chaos and performance
```
Write tests/chaos: kill gateway mid-step; corrupt a provider response; provider returns
infinite stream; clock jumps; disk full; DB locked; 429 storm. Expected: no crash, no data
loss, helpful messages. Performance: measure routing overhead p95 (target < 150 ms),
memory idle (< 300 MB), start time (< 3 s). Record numbers.
```

### T-11.9 Known limitations list
`docs/LIMITATIONS.md`: provider changes, small models, task-level replay approximation, CPU-only slowness, unsigned builds, estimated forecasts. Honest statements increase trust.

## 3. Acceptance
- [ ] Preregistration committed before final runs; suite hashed
- [ ] Outcome matrix complete (or documented gaps)
- [ ] Tables/figures regenerate from raw data with one command
- [ ] Ops vs baselines result stated honestly with CIs (win/lose/mixed)
- [ ] No high security findings open; chaos tests pass
- [ ] Performance numbers recorded vs targets

## 4. Time budget
Suite 2h · matrix setup 1h (runs in background) · simulator 2h · stats/figures 1.5h · live runs 1h · analytics 0.5h · security/chaos 2h · limitations 0.5h · ritual 0.5h.

## 5. Cut rules and risks
- Cut order: public benchmark subset → live comparison (keep 10 tasks) → extra baselines (keep 4).
- Never cut: preregistration, outcome matrix, paired stats, security fixes.
- Risk: free-tier quota blocks the matrix. Reduce pool/tasks or run across more hours; mocks cannot replace real outcomes in the paper.

## 6. Handoff to Day 12
Fill `inputs/day12_inputs.md`: top 3 numbers you want in the headline, your launch channels, and 5 people who will try Ops tomorrow.
