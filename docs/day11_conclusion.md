# Day 11 conclusion — evaluation, analytics, and honest hardening

Ops now has a reproducible evaluation pipeline, opt-in analytics export, and a documented
security/performance baseline. The evaluation result is **not a win**: on the current
synthetic matrix, Ops full does not beat best-single at the pre-registered 100-request budget,
and it is worse at 25 requests/day. The value of Day 11 is the verification machinery and
the honest labels, not a claimed benchmark victory.

## What works

- **Frozen suite.** Thirty locally authored tasks across bugfix, feature, refactor,
  tests/docs, web UI, and data/devops ship with starters, references, hidden tests, timeouts,
  and difficulty labels. The suite hash is
  `9c6db32fbbbc0905d5f6c2d1b2b9172f8cccdb0235e18645f8827648f10f28ff`; suite verification
  detects tampering.
- **Outcome matrix.** `eval/run_matrix.py` schedules repeated model-task runs through the
  gateway, spreads them across simulated hours, records pass/fail, tokens, latency, cost,
  errors, and is resumable. The current run produced 270 synthetic records
  (30 tasks x 3 models x 3 repeats).
- **Replay and baselines.** `eval/replay/sim.py` replays eleven policies over the matrix with
  configurable budgets, resets, deadlines, and a fixed seed. The report covers best-single,
  manual-switch, fallback-on-429, round-robin, cheapest-first, RouteLLM-style, and the Ops
  ablations.
- **Statistics and regeneration.** Paired McNemar, BCa bootstrap intervals, Holm correction,
  Wilcoxon, effect sizes, CSV/Markdown tables, and SVG figures regenerate from raw data with
  `scripts/build_part11_report.py`.
- **Analytics.** Studio and the API expose success by task type/model, switches over time,
  quota utilisation, savings, and ETA accuracy. Export is explicitly opt-in, previewed before
  send, and redacts keys, prompts, request IDs, and emails in the tested paths.
- **Security hardening.** Provider base URLs reject SSRF targets and embedded credentials;
  the verifier blocks path traversal; Studio adds CSP/security headers and a 2 MiB request
  body limit; analytics routes require auth and CSRF for mutations.
- **Chaos checks.** Corrupt decision-log lines are ignored, a 429 storm returns a structured
  helpful error, and resuming the matrix does not duplicate raw rows.
- **Performance harness.** The in-process ASGI mock run records routing p50/p95, startup,
  and peak RSS against the plan targets.

## Evidence

- `pytest`: **254 passed**.
- `ruff check .`: all checks passed.
- `ruff format --check .`: **279 files** already formatted.
- `mypy src/ops`: success, no issues in **118** source files.
- Suite verification: valid, 30 tasks, expected hash equals actual.
- Evaluation run: 270 synthetic rows; replay produced 44 budget/policy summaries; report and
  artifacts regenerated from the current suite hash.
- Performance (50 iterations, in-process mock, this host):
  - routing overhead p50 **35.175 ms**, p95 **37.944 ms** (target < 150 ms) — pass
  - startup **51.166 ms** (target < 3 s) — pass
  - peak RSS **107.41 MiB** (target < 300 MB) — pass
  - numbers are host-specific and not a cross-platform guarantee
- The perf harness originally used Python 3.14's `ru_maxrss`, which reported an invalid
  value on this host; it now reads Linux `VmHWM` and keeps a portable fallback.

## Result

| Budget | Best-single | Ops full | Relative gain | Risk difference 95% CI | Holm p |
|---:|---:|---:|---:|---|---:|
| 25 | 0.900 | 0.700 | -22.2% | [-0.433, -0.100] | 0.1250 |
| 50 | 1.000 | 1.000 | +0.0% | [+0.000, +0.000] | 1.0000 |
| 100 | 1.000 | 1.000 | +0.0% | [+0.000, +0.000] | 1.0000 |
| 200 | 1.000 | 1.000 | +0.0% | [+0.000, +0.000] | 1.0000 |

These are synthetic pipeline outcomes. They are not a live benchmark and must not be used in
a paper or pitch as evidence that Ops beats a baseline. The pre-registered outcome is
**no win**.

## Acceptance status

| Requirement | Result |
|---|---|
| Preregistration written before final experiments; suite hashed | Written and amended once to correct the task count; current suite hash verified |
| Outcome matrix complete or gaps documented | 270 synthetic rows complete for the current suite; live rows absent |
| Tables/figures regenerate from raw data with one command | `scripts/build_part11_report.py` regenerates report, CSV/Markdown, and SVG |
| Ops vs baselines stated honestly with CIs | Synthetic no-win result recorded with paired intervals and Holm p-values |
| No high security findings open; chaos tests pass | Local hardening and chaos checks pass; no external audit was performed |
| Performance numbers recorded vs targets | All three targets pass on this host; values saved in `docs/reports/part11_performance.json` |

## Honest limitations

- The model pool is mock-only. No real free-tier accounts, keys, quotas, or reset windows
  were available, and no paid reference model was used.
- The planned live comparison (10-20 tasks against fallback-on-429 and a single model) was
  not run.
- The suite has 30 local tasks; the optional public-benchmark subset was not added.
- The Analytics screen and export flow are API-tested, not browser- or screen-reader-tested.
- No fresh Ubuntu container/VM, Windows/macOS runner, or Android device run was performed.
- Full details are in `docs/LIMITATIONS.md`.

## Design decisions

The evaluation uses the same gateway and verifier paths as the product, with model pinning so
a matrix row is attributable to one model. All synthetic rows carry `is_synthetic: true`, and
the report repeats that label next to the headline numbers. Statistics are dependency-free so
the pipeline runs offline, and every figure is regenerated from raw JSONL rather than edited
by hand. Analytics export is opt-in and preview-first so a user sees the redacted payload
before anything leaves the machine.

## Next

Day 12 is launch and business. The headline should not claim an evaluation win. The honest
message is: Ops is runnable, has a reproducible evaluation harness, and has a documented
no-win synthetic result that still needs a real model pool and live trial. Missing inputs are
the real model pool, account limits/reset windows, paid-reference decision, live task set,
and launch channels.
