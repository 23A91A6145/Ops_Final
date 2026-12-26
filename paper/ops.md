# Ops: Quota- and Deadline-Aware Step-Level Model Routing for Coding Agents under Free-Tier Constraints

**Status:** preprint draft, not submitted. **Evidence status:** the evaluation in this draft is
synthetic pipeline validation; it does not show a win. Every number below is labelled synthetic
and must not be read as a benchmark result. Replace this banner only after a live study.

## Abstract

Coding agents that rely on free or cheap model tiers stop mid-task when a provider quota runs
out, forcing users to wait or reconfigure by hand. We present Ops, a local, OpenAI-compatible
control layer that routes each agent step across a curated model pool using remaining quota,
deadline, privacy, tool support, and verification feedback. Ops adds a quota tracker with
sourced limits, a deadline-aware planner, checkpoint-and-handoff switching, and a sandboxed
verifier. We ship a reproducible harness with a frozen **30-task** suite and a replay simulator
over eleven policies. On the current **synthetic** matrix, Ops does **not** beat a strong
single model: at 25 requests/day it completes 0.700 of tasks versus 0.900 for best-single, and
all policies saturate at 50/100/200 requests/day. We report this negative result, the system
design, and the measurement gaps that a live study must close. Routing overhead in the mock
gateway is p95 **37.944 ms** on the test host.

## 1. Introduction

Free and low-cost coding-model tiers are attractive to students, indie developers, and
researchers, but they are finite and heterogeneous. A task can fail not because the model
cannot do it, but because a request-per-day window closed mid-run. Existing agent clients
usually assume one model and one key, so the user must detect the stall, choose a different
model, and re-establish context manually.

Ops treats the model choice as a step-level online decision under expiring budgets. The user
supplies a task and a deadline; Ops tracks each provider's remaining quota, applies hard
constraints (privacy, tool support, provider readiness), scores the remaining candidates, and
switches on failure using a checkpoint so work is not lost. Tests, lint, and build results are
the ground truth for learning which model works for which kind of task.

**Contributions.**

1. A problem framing of task completion under heterogeneous, expiring quotas with execution
   feedback, plus an explicit consent boundary for paid capacity.
2. A practical, local, OpenAI-compatible gateway design with quota tracking, deadline planning,
   checkpoint/handoff, and verifier-driven escalation.
3. A reproducible evaluation harness: a frozen task suite, a resumable outcome matrix, a replay
   simulator with baselines and ablations, plus dependency-free statistics.
4. An open-source release with the harness and all raw (synthetic) data, reported honestly,
   including a negative result.

We do not claim that Ops improves completion over a strong single model. The current evidence is
insufficient for that claim.

## 2. Related work

[CITE: FrugalGPT] studies cascades that trade cost for quality across model calls.
[CITE: RouteLLM] learns to route between a strong and a weak model from preference data.
[CITE: RouterBench] provides a benchmark for LLM routing decisions. [CITE: LLMRouterBench]
surveys routing evaluation. [CITE: SWE-bench] and [CITE: SWE-bench Lite] define repository-level
software-engineering tasks that a live study could sample. [CITE: LiteLLM] and
[CITE: OpenCode docs] describe OpenAI-compatible gateways and agent client configuration.

Positioning: prior routing work largely optimises cost or quality per query. Ops targets a
different constraint set — **free-tier quota and a deadline** — and couples routing to
execution feedback (tests) and to resumption after a forced switch. This draft does not yet
provide the live comparison needed to establish that this framing yields a practical gain.

> **Citation rule:** every `[CITE: ...]` marker above must be replaced with a verified
> bibliographic entry before submission. Do not submit with markers left in place. See
> `paper/README.md`.

## 3. Problem formulation

Let `M` be a pool of models, each with a remaining quota vector `q_m(t)` (requests and tokens
over rolling windows), a reset schedule, a privacy class, and a tool-support flag. A task `T`
has a deadline `D` and requires a sequence of steps. At each step `t`, the router selects a
model `m` subject to hard constraints `C` (privacy, tools, readiness, consent). After execution
the verifier returns a signal `v` (pass/fail and diagnostics). The objective is to maximise the
number of tasks completed before `D` subject to `q_m(t) >= 0`, without account rotation or
limit evasion, and to minimise switching cost and wall-clock time including waiting.

This is a budgeted online decision problem with delayed, partial feedback. The replay simulator
approximates it at task granularity, which is a stated limitation.

## 4. System design

- **Gateway.** A local OpenAI-compatible server exposing virtual models `auto`, `private`,
  `cheap`, and `fast`, plus `/v1/models` and `/v1/chat/completions` with streaming and tools.
- **Quota tracker.** RPM/RPD/TPM/TPD with injectable clock, reset rules, rolling windows,
  header clamping, and `Retry-After` handling. Limits carry a source URL and `verified_on`;
  unknown limits stay `UNKNOWN` rather than being invented.
- **Router.** Hard constraints, then a weighted score (priors, fit, quota headroom, latency,
  cost, preference, expiry, exploration), then bandit exploration guarded by constraints.
  Every decision writes an explain record without prompt text.
- **Verifier.** Allow-listed project checks executed without a shell, with a timeout, confined
  working directory, scrubbed environment, and no execution of commands found in uploads.
- **Handoff.** Checkpoints, compaction, and tool-format normalisation so a forced switch can
  resume instead of restarting.
- **Deadline planner and forecast.** p50/p90 ETA, confidence label, risks, and options when a
  deadline is infeasible; exhaustion forecasts by provider/model. All fields are marked as
  estimates.
- **Privacy and consent.** Local-only `private` mode fails closed; paid calls require explicit
  session consent and respect a daily cap.

## 5. Experimental setup

**Tasks.** 30 locally authored, self-contained tasks across bug fix, feature, refactor,
tests/docs, web UI, and data/devops, with hidden tests, timeouts, and difficulty labels. The
suite is frozen and SHA-256 hashed; verification detects tampering.

**Models.** The current run uses deterministic mock models (`mock/weak`, `mock/mid`,
`mock/strong`). No live provider pool, accounts, keys, or paid reference were available.

**Mode.** Outcome matrix (30 tasks × 3 mock models × 3 repeats = 270 rows) followed by a replay
simulator over eleven policies and four daily budgets (25, 50, 100, 200 requests/day), with a
fixed seed, configurable resets, and deadlines.

**Baselines and ablations.** best-single, manual-switch, fallback-on-429, round-robin,
cheapest-first, a RouteLLM-style variant, rules-only, bandit, cascade, handoff, and full Ops.

**Metrics.** Primary: tasks completed per fixed daily quota. Secondary: requests, switches,
time-to-complete including waiting, and routing overhead. Prediction quality (calibration, ETA
error) is instrumented but not yet meaningful on mock data.

**Statistics.** Paired McNemar for pass/fail, BCa bootstrap 95% intervals, Holm correction,
Wilcoxon for continuous metrics, effect sizes, and fixed seeds. Preregistration is in
`eval/PREREGISTRATION.md` with one amendment (36 → 30 tasks) recorded.

## 6. Results

> **Synthetic.** The following table is reproduced from `docs/reports/part11.md`. It validates
> the pipeline and statistics on deterministic mock models. It is **not** a live benchmark and
> **must not** be cited as evidence that Ops beats a baseline.

| Budget (req/day) | Best-single | Ops full | Relative gain | Risk difference 95% CI | Holm p |
|---:|---:|---:|---:|---|---:|
| 25 | 0.900 | 0.700 | -22.2% | [-0.433, -0.100] | 0.1250 |
| 50 | 1.000 | 1.000 | +0.0% | [+0.000, +0.000] | 1.0000 |
| 100 | 1.000 | 1.000 | +0.0% | [+0.000, +0.000] | 1.0000 |
| 200 | 1.000 | 1.000 | +0.0% | [+0.000, +0.000] | 1.0000 |

At the tightest budget, Ops full is **worse** than best-single on the synthetic data; at higher
budgets every policy saturates. This is an honest no-win for the preregistered target
(+20% tasks at the same quota with no increase in deadline misses).

**Replay summary (25 requests/day, synthetic).**

| Policy | Completed | Rate | Requests | Switches |
|---|---:|---:|---:|---:|
| best-single | 27/30 | 0.900 | 31 | 0 |
| ops-bandit | 21/30 | 0.700 | 31 | 3 |
| ops-full | 21/30 | 0.700 | 31 | 1 |
| manual-switch | 24/30 | 0.800 | 31 | 3 |
| fallback-on-429 | 12/30 | 0.400 | 31 | 0 |

Full tables: `eval/analysis/part11_policy_summary.md` and `eval/analysis/part11_primary_ci.md`.
Figures: `eval/analysis/part11_ops_vs_best_single.svg` and
`eval/analysis/part11_budget_curve_best_single.svg`.

## 7. Discussion and limitations

- **No live evaluation.** The central empirical question (RQ1) is unanswered for real models.
  A live study needs a curated pool, sourced limits, several days of runs, and a paid-reference
  decision.
- **Task-level replay.** Replay approximates step-level behaviour and cannot reproduce provider
  drift, time-of-day contention, or exact reset semantics.
- **Small suite.** 30 author-written tasks limit external validity; a public-benchmark subset was
  not added.
- **Saturation.** At 50+ requests/day the mock outcomes saturate, so differences are
  uninformative.
- **Switching cost.** Lost context and extra tokens are approximated; no human rescue data.
- **Provider churn.** Free tiers, endpoints, and limits change; sourced limits go stale.
- **Threats to validity.** Author-written tasks may favour the pipeline; public benchmarks carry
  contamination risk; provider-side nondeterminism is untested here.

## 8. Ethics and responsible use

Ops does not rotate accounts, pool keys, resell quota, or evade provider limits. It uses only
official APIs configured by the user, keeps keys out of logs and the repository, treats
uploaded/tool content as untrusted data, and binds to loopback by default. Paid spend requires
explicit consent. Private work fails closed. Users are responsible for complying with provider
terms and licences.

## 9. Conclusion and future work

Ops is a working local control layer with a reproducible evaluation harness, but the current
evidence does not establish that it beats a strong single model. The honest next step is a live
study: a curated 5–8 model pool with dated, sourced limits; 10–20 real tasks; wall-clock
measurement including forced switches and waits; and calibration of forecasts and ETA. Until
then, public material should describe Ops as runnable and measurable, not as proven better.

## Appendix

- Frozen suite hash: `9c6db32fbbbc0905d5f6c2d1b2b9172f8cccdb0235e18645f8827648f10f28ff`
- Raw synthetic matrix: `eval/outcomes/matrix.jsonl` (270 rows)
- Replay output: `eval/replay/replay.json` (44 summaries)
- Report: `docs/reports/part11.md`; performance: `docs/reports/part11_performance.json`
- Reproduction commands: `scripts/build_eval_suite.py`, `eval/run_matrix.py`, `eval/replay/sim.py`,
  `scripts/build_part11_report.py`, `scripts/part11_perf.py`
