# PART_11 pre-registration

Status: frozen before final outcome-matrix analysis. This file may be amended only before
the final run; every amendment must be dated and explained.

## Study question

Does Ops complete more coding tasks than a pre-registered best-single-model baseline under
the same daily request quota, deadline, and model pool?

## Scope and data

- Suite: the local 30-task frozen suite under `eval/tasks/`, SHA-256 hash recorded in
  `eval/tasks/manifest.json`. Public-benchmark tasks, if added, form a separately labelled
  stratum and do not change the primary result.
- Models: 5-8 models from the Data Hub catalogue when available. Until live accounts exist,
  use deterministic mock or imported fixture outcomes and label every artifact
  `is_synthetic: true`.
- Repeats: `k=3` per model-task pair when quota allows; otherwise `k=1` and report the gap.
- Budgets: 25, 50, 100, and 200 total pool requests per simulated day.
- Resets: daily at 00:00 UTC. Deadlines: the three Day 7 scenarios.
- A task counts as completed only when its hidden tests pass before the deadline.

## Baselines and arms

Pre-registered baseline: best-single. The model is selected by the highest suite success
rate on a disjoint calibration split, with ties broken by lower observed latency, then by
lexicographic model id. The rule is fixed before final outcomes are inspected.

Comparison arms:

1. best-single
2. manual-switch emulation
3. fallback-on-429
4. round-robin
5. cheapest-first cascade
6. RouteLLM-style difficulty router (documented local variant)
7. Ops rules
8. Ops rules + bandit
9. Ops rules + cascade
10. Ops rules + handoff cost
11. Ops full

The primary contrast is Ops full versus best-single. Arms 7-10 are ablations. If live
accounts are unavailable, all comparisons are synthetic pipeline checks, not product claims.

## Primary metric and target

Primary metric: equal-weight task completion rate at each budget, computed over distinct
tasks and averaged across the pre-registered repeats. A task passes if any attempt selected
by the policy passes before its deadline, without exceeding the budget.

Target: a relative gain of at least **+20%** over best-single at the 100-request budget.
Secondary metrics:

- tasks completed per 100 requests
- time to completion, including waiting and resets
- number of escalations and model switches
- switching cost in tokens and dollars
- calibration error and ETA absolute error
- provider errors, rate-limit interruptions, and abandoned tasks

## Statistical analysis

- Two-sided alpha: 0.05. Confidence level: 95%.
- Paired binary outcomes: exact McNemar when discordant pairs are fewer than 25; otherwise
  mid-p McNemar.
- Paired continuous outcomes: two-sided Wilcoxon signed-rank, with zero differences
  described rather than silently dropped.
- Interval estimates: paired BCa bootstrap over tasks with 10,000 resamples and seed
  `20261202`; report the number of paired tasks and the interval method.
- Effect sizes: paired risk difference, McNemar odds ratio for binary outcomes, and
  matched-pairs rank-biserial correlation for continuous outcomes.
- Multiplicity: Holm-Bonferroni over the four primary budget tests. Other baselines and
  metrics are secondary/exploratory and must be labelled as such.
- Missing data: provider errors are failures for intent-to-treat completion unless the
  attempt never reached the provider. Invalid fixtures are excluded only before the final
  run. No post-hoc removal of failed model attempts.

## Decision rule

- **Win:** 100-budget relative gain is at least +20%, the paired 95% interval for the risk
  difference excludes zero, and the Holm-adjusted test is significant.
- **Mixed:** the interval excludes zero but the +20% target is not met.
- **No win:** the interval includes zero or Ops performs worse.
- Report every outcome, including losses. Do not describe a synthetic result as a live
  benchmark result.

## Quotas, exclusions, and stopping

- The outcome-matrix runner may execute at most the scheduled budget per simulated day and
  must record each gap and reset.
- A 100-row pilot may check schema, resume behaviour, and runtime only. Do not choose
  models, tasks, or metrics after inspecting pilot pass rates.
- Final analysis begins only after the suite hash and this file are frozen and the raw
  JSONL files are registered.
- Stop early only for a safety defect, a secret exposure, or unusable data. Record the stop
  reason and do not replace the planned analysis with a favourable subset.

## Artifacts

- `eval/outcomes/*.jsonl`: raw matrix records
- `eval/replay/`: replay outputs
- `eval/analysis/`: CSV, Markdown, and figure outputs
- `docs/reports/part11.md`: final report with n, dates, budgets, limitations, and CIs
- `docs/LIMITATIONS.md`: known limitations

## Known unknowns at freeze

- Real model pool, provider quotas, reset windows, and paid-reference budget.
- Whether any live provider trial will be permitted.
- The optional public-benchmark subset.
- Whether the final matrix reaches `k=3`; report actual k and gaps.

## Amendment log

- 2026-12-02: corrected the suite size from 36 to the actual frozen 30 tasks after the
  suite was regenerated. No models, tasks, metrics, budgets, or outcomes were selected
  based on results. The regenerated synthetic matrix uses suite hash
  `9c6db32fbbbc0905d5f6c2d1b2b9172f8cccdb0235e18645f8827648f10f28ff`.
