# PART_11 evaluation statistics research

Date: 2026-12-02. Scope: benchmark lifecycle, paired small-sample statistics, and qualified claims for `ops eval`. Research only; no Ops benchmark results are asserted.

Confidence labels: **High** = official standard/docs or peer-reviewed source; **Medium** = preprint/vendor engineering post; **Low** = Ops-specific design inference.

## Verified sources

| Source | URL | Claim | Confidence |
|---|---|---|---|
| NIST AI 800-2 initial public draft, 2026-01-29 | https://nvlpubs.nist.gov/nistpubs/ai/NIST.AI.800-2.ipd.pdf | Automated benchmark evaluation has three stages: define measurement target and select benchmark; implement and run evaluation; analyze and report. | High |
| NIST news, 2026-01-29 | https://www.nist.gov/news-events/news/2026/01/towards-best-practices-automated-benchmark-evaluations | Document what a benchmark measures before running it; report uncertainty; repeat trials; keep claims qualified. | High |
| Adding Error Bars to Evals | https://arxiv.org/abs/2411.00640 | Treat evals as experiments; report `n` with standard errors/CIs; pair the same items and cluster grouped items. | Medium |
| Small-sample AI evaluation recommendations | https://arxiv.org/pdf/2609.35815v1 | For `N < 100`, prefer exact/mid-p McNemar for binary outcomes and Wilcoxon signed-rank for continuous outcomes; avoid over-trusting bootstrap CIs; use simultaneous/FWER corrections for families. | Medium |
| MLflow comparing evaluation runs | https://mlflow.org/docs/latest/genai/eval-monitor/comparing-evaluation-runs | Paired binary uses exact binomial when fewer than 25 discordant pairs; numeric uses Wilcoxon; BCa bootstrap works on paired differences; seeded CIs are reproducible. | High |
| Snowflake coding-agent benchmarking | https://www.snowflake.com/en/blog/engineering/Benchmarking-coding-agents/ | Hidden tests decide pass/fail; an empty change must fail and a real fix must pass; an LLM judge should filter, not score. | Medium |
| GroundLM 2026 judge reliability | https://aclanthology.org/2026.groundlm-1.64/ | Judge verdicts flip 11-14% on identical reruns; judge-only release decisions are unreliable. | High |
| LLM judge reliability preprint | https://arxiv.org/abs/2609.34198 | Judge error is version-dependent; audit paired/current outputs instead of stored verdicts. | Medium |

Local anchors: `AGENTS.md:15-16,26-28`; `eval/analysis/calibration.py`; `docs/research/part07_forecast_calibration.md`.

## Claims

- An eval result is a sample from an experiment, not a property of a model alone: `n`, seed, suite, provider/model versions, and environment are part of the result. **Confidence: High.**
- The measurement target and benchmark definition must be written before runs; after runs, report uncertainty, repeated trials, and claims limited to tested conditions. **Confidence: High.**
- With 30-40 tasks and `k = 1-3` trials, effects are directional unless intervals are tight; bootstrap-only intervals are fragile. **Confidence: Medium.**
- Hidden tests are the pass/fail oracle; judge output is a triage filter, not a score or release gate. **Confidence: Medium.**
- Judge verdicts can flip 11-14% on identical reruns and vary by judge version. **Confidence: High** for the reported finding; **Medium** for Ops exposure until reproduced locally.

## Implications for Ops

### Suite and run contract

- Freeze the suite before the run: stable suite ID, per-task IDs, hidden test hashes, and one `suite_sha256`. Any change starts a new suite; do not compare across hashes without a bridge run. **Confidence: Medium.**
- Keep hidden tests outside prompts, logs, exports, and agent-visible files. Include sanity checks: an empty change MUST fail and a known real fix MUST pass. Fail the run if either sanity check is wrong. **Confidence: Medium.**
- Pre-register before runs: hypothesis, primary/secondary metrics, budget tiers `25/50/100/200`, `k = 1-3` seeded trials, exclusions, stopping rule, pairing key, statistical tests, judge version, and abstention rule. **Confidence: High.**
- Provide one-command regeneration from manifest plus seed: suite + trials + budget + seed produces raw events, metrics, plots, and report. No hand-edited result files. **Confidence: Low.**

### Metrics

- Primary metric: tasks completed per quota tier (budgets `25/50/100/200`). Always show numerator and denominator; never hide unfinished or blocked tasks. **Confidence: Medium.**
- Secondary metrics: time-to-complete including queue/deferral waiting, escalations, provider/model switches, ETA error against observed completion, and success calibration (Brier/ECE with reliability bins). **Confidence: Medium.**
- Label synthetic fixtures with `is_synthetic=true`, generator, seed, and fixture hash; keep synthetic, mock, and real-outcome results in separate tables. **Confidence: Medium.**

### Analysis

- Pair the same task/trial across systems. Binary: exact/mid-p McNemar, or exact binomial with fewer than 25 discordant pairs. Continuous: Wilcoxon signed-rank. For paired differences, use seeded BCa bootstrap; cluster grouped tasks and apply simultaneous/FWER corrections across metric families. **Confidence: High.**
- Report `n`, trial count, discordant counts, effect sizes, standard errors/CIs, seeds, missing trials, failed trials, and judge version. Avoid the word "significant" unless the threshold and correction were pre-registered. **Confidence: High.**
- Small-n caveat: `N = 30-40` and `k = 1-3` have low power. Widen claims or abstain when intervals cross the practical threshold, seeds disagree, the suite hash drifts, or the judge version changes. **Confidence: Medium.**

### Release claims

- No judge-only release decisions. Use the judge to filter and trigger paired human audits on current outputs; hidden tests remain the primary oracle. **Confidence: High.**
- Qualify every claim with suite hash, budgets, trial count, provider/model versions, and judge version; say what was measured, not "Ops is better". **Confidence: High.**
- No commits, releases, or measured Ops results are asserted in this note. **Confidence: High.**

## Limitations / abstention

- Preprints and vendor posts are narrower than standards; the 25-discordant-pair cutoff and 11-14% flip rate are source-specific, not universal constants. **Confidence: Medium.**
- Hidden tests measure specified tasks, not production quality; synthetic labels prevent contamination but cannot prove real behaviour. **Confidence: Medium.**
- If evidence is insufficient, write `verdict: abstain` with reason codes and send no ranking or winner. **Confidence: High.**
