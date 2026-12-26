# Evaluation summary

Canonical sources:

- `docs/reports/part11.md` — generated report
- `docs/reports/part11_performance.json` — performance numbers
- `eval/outcomes/matrix.jsonl` — 270 synthetic rows
- `eval/replay/replay.json` — 44 budget/policy summaries
- `eval/PREREGISTRATION.md` — preregistered protocol and amendment log
- `docs/LIMITATIONS.md` — caveats
- `paper/ops.md` — preprint draft

## What was done

- Frozen 30-task suite with hidden tests, timeouts, difficulty, and a SHA-256 hash.
- Resumable outcome matrix over three mock models and three repeats.
- Replay simulator over eleven policies and four daily quotas (25/50/100/200 requests/day).
- Paired statistics (McNemar, BCa bootstrap, Holm, Wilcoxon), effect sizes, CSV/Markdown/SVG.
- Performance harness for routing p50/p95, startup, and peak RSS.

## Result (synthetic — do not cite as a win)

| Budget | Best-single | Ops full | Relative gain | 95% CI | Holm p |
|---:|---:|---:|---:|---|---:|
| 25 | 0.900 | 0.700 | -22.2% | [-0.433, -0.100] | 0.1250 |
| 50 | 1.000 | 1.000 | +0.0% | [+0.000, +0.000] | 1.0000 |
| 100 | 1.000 | 1.000 | +0.0% | [+0.000, +0.000] | 1.0000 |
| 200 | 1.000 | 1.000 | +0.0% | [+0.000, +0.000] | 1.0000 |

This is an honest **no-win** for the preregistered target. It validates the pipeline, not a
product advantage.

## Gaps

- No live model pool, accounts, keys, sourced numeric limits, or paid reference.
- No live end-to-end comparison; no public-benchmark subset.
- No external audit; analytics UI not browser-tested.

## Reproduce

```bash
python scripts/build_eval_suite.py --root eval/tasks
python eval/run_matrix.py --models mock/weak,mock/mid,mock/strong --repetitions 3 --requests-per-hour 500
python eval/replay/sim.py
python scripts/build_part11_report.py
python scripts/part11_perf.py
```
