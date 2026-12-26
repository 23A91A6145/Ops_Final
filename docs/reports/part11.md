# PART_11 evaluation report

Generated: 2026-12-02T14:06:19+00:00

- Data: synthetic pipeline check
- Suite hash: `9c6db32fbbbc0905d5f6c2d1b2b9172f8cccdb0235e18645f8827648f10f28ff`
- Tasks: 30
- Budgets: 25, 50, 100, 200 requests/day
- Seed: 20261202

## Primary contrast

| Budget | Baseline | Ops full | Relative gain | Risk difference 95% CI | p (Holm) |
|---:|---:|---:|---:|---|---:|
| 25 | 0.900 | 0.700 | -22.2% | [-0.433, -0.100] | 0.1250 |
| 50 | 1.000 | 1.000 | +0.0% | [+0.000, +0.000] | 1.0000 |
| 100 | 1.000 | 1.000 | +0.0% | [+0.000, +0.000] | 1.0000 |
| 200 | 1.000 | 1.000 | +0.0% | [+0.000, +0.000] | 1.0000 |

These are synthetic matrix outcomes for pipeline validation. They are not a live benchmark result and must not be used in the paper or pitch.

## Replay policy table

| Budget | Policy | Completed | Rate | Requests | Switches |
|---:|---|---:|---:|---:|---:|
| 25 | best-single | 27/30 | 0.900 | 31 | 0 |
| 25 | manual-switch | 24/30 | 0.800 | 31 | 3 |
| 25 | fallback-on-429 | 12/30 | 0.400 | 31 | 0 |
| 25 | round-robin | 20/30 | 0.667 | 31 | 4 |
| 25 | cheapest-first | 13/30 | 0.433 | 31 | 5 |
| 25 | routellm-style | 14/30 | 0.467 | 31 | 1 |
| 25 | ops-rules | 14/30 | 0.467 | 31 | 1 |
| 25 | ops-bandit | 21/30 | 0.700 | 31 | 3 |
| 25 | ops-cascade | 13/30 | 0.433 | 31 | 5 |
| 25 | ops-handoff | 15/30 | 0.500 | 31 | 5 |
| 25 | ops-full | 21/30 | 0.700 | 31 | 1 |
| 50 | best-single | 30/30 | 1.000 | 34 | 0 |
| 50 | manual-switch | 29/30 | 0.967 | 38 | 8 |
| 50 | fallback-on-429 | 25/30 | 0.833 | 59 | 0 |
| 50 | round-robin | 29/30 | 0.967 | 44 | 14 |
| 50 | cheapest-first | 28/30 | 0.933 | 53 | 23 |
| 50 | routellm-style | 28/30 | 0.933 | 53 | 8 |
| 50 | ops-rules | 28/30 | 0.933 | 53 | 8 |
| 50 | ops-bandit | 30/30 | 1.000 | 43 | 10 |
| 50 | ops-cascade | 28/30 | 0.933 | 53 | 23 |
| 50 | ops-handoff | 30/30 | 1.000 | 47 | 17 |
| 50 | ops-full | 30/30 | 1.000 | 40 | 6 |
| 100 | best-single | 30/30 | 1.000 | 34 | 0 |
| 100 | manual-switch | 29/30 | 0.967 | 38 | 8 |
| 100 | fallback-on-429 | 25/30 | 0.833 | 59 | 0 |
| 100 | round-robin | 29/30 | 0.967 | 44 | 14 |
| 100 | cheapest-first | 28/30 | 0.933 | 53 | 23 |
| 100 | routellm-style | 28/30 | 0.933 | 53 | 8 |
| 100 | ops-rules | 28/30 | 0.933 | 53 | 8 |
| 100 | ops-bandit | 30/30 | 1.000 | 43 | 10 |
| 100 | ops-cascade | 28/30 | 0.933 | 53 | 23 |
| 100 | ops-handoff | 30/30 | 1.000 | 47 | 17 |
| 100 | ops-full | 30/30 | 1.000 | 40 | 6 |
| 200 | best-single | 30/30 | 1.000 | 34 | 0 |
| 200 | manual-switch | 29/30 | 0.967 | 38 | 8 |
| 200 | fallback-on-429 | 25/30 | 0.833 | 59 | 0 |
| 200 | round-robin | 29/30 | 0.967 | 44 | 14 |
| 200 | cheapest-first | 28/30 | 0.933 | 53 | 23 |
| 200 | routellm-style | 28/30 | 0.933 | 53 | 8 |
| 200 | ops-rules | 28/30 | 0.933 | 53 | 8 |
| 200 | ops-bandit | 30/30 | 1.000 | 43 | 10 |
| 200 | ops-cascade | 28/30 | 0.933 | 53 | 23 |
| 200 | ops-handoff | 30/30 | 1.000 | 47 | 17 |
| 200 | ops-full | 30/30 | 1.000 | 40 | 6 |

## Figures

- [Ops vs best-single](../../eval/analysis/part11_ops_vs_best_single.svg)
- [Best-single budget curve](../../eval/analysis/part11_budget_curve_best_single.svg)

## Limitations

The current matrix is mock/synthetic unless `mode=gateway` was used with live accounts. Replay is task-level and cannot reproduce provider drift, prompt-specific failures, or exact quota resets. Treat synthetic results as engineering checks only.
