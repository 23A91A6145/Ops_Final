# PART_05 routing research

Date: 2026-12-01. Scope: research notes for `src/ops/router/`, cascade, evaluation and `ops explain`. Research only; no code or docs outside this file were changed.

## Verified sources

| Topic | URL | Use |
|---|---|---|
| Thompson sampling | https://proceedings.neurips.cc/paper_files/paper/2011/hash/e53a0a2978c28872a4505bdb51db06dc-Abstract.html | Probability-matching/Bernoulli Beta posterior baseline; regret framing. |
| RouteLLM | https://arxiv.org/abs/2406.18665 | Learned strong/weak routing baseline; not quota/privacy aware. |
| FrugalGPT | https://arxiv.org/abs/2305.05176 | Cascades from cheaper to stronger models under a quality constraint. |
| Calibration | https://proceedings.mlr.press/v70/guo17a.html | Platt/temperature calibration, held-out fitting, reliability framing. |
| Platt/sigmoid and isotonic details | https://scikit-learn.org/stable/modules/calibration.html | Definitions only; Ops must not add scikit-learn. Isotonic needs ~1000+ samples to avoid overfitting. |
| Nearest-prototype classification | https://scikit-learn.org/stable/modules/neighbors.html#nearest-centroid-classifier | Centroid/prototype concept only; reimplement with stdlib. |
| Deterministic RNG | https://docs.python.org/3/library/random.html | `random.Random(seed)`, `betavariate`, `getstate`/`setstate`; algorithms may change across Python versions, so record seed + Python version. |
| Quota/expiry semantics | https://openrouter.ai/docs/api/reference/limits | Official example of `expires_at`, UTC reset windows, remaining quota fields and `Retry-After`; no numbers hardcoded in Ops. |

Local anchors: `plan/PART_05.md:19-90`, `plan/OPS_PROMPT_PLAN.md:877-895,1284-1314`, `AGENTS.md:17-31`, `src/ops/router/policy.py:125-157`, `src/ops/router/scoring.py:19-73`, `src/ops/router/classifier.py:10-62`, `src/ops/index/embed.py:10-35`, `src/ops/config.py:30-51,154-163`, `plan/PART_07.md:44-61`.

## Project constraints

- Offline/mock only: no provider/network calls in unit tests; no real quota burn.
- No new dependencies. Use Python stdlib (`random`, `math`, `hashlib`, `json`, `dataclasses`) plus existing pydantic, YAML and `hash_embedding`/`cosine` from `src/ops/index/embed.py`.
- Deterministic seeds: one `random.Random(seed)` per sim/bandit/calibration component; no module-global randomness; persist seed, config hash, Python version and outcome-matrix hash with every result.
- All weights, thresholds, priors and caps in `ops.yaml`/config models; no constants in code except mathematical identities.
- No secret or prompt logging. Explain records contain labels, rule IDs, scores, reasons and counts only (existing test asserts prompt text absent at `tests/unit/test_part03_router.py:76-92`).
- Every routing decision writes an explain record (`AGENTS.md` rule 8).
- Never cut hard constraints, verifier, or explain records. Cut order if time is short: logistic predictor → embedding stage → L3 paid.
- Full cost/privacy gates are PART_07. PART_05 must still honour `mode.local_only`, `mode.free_only`, `privacy.allow_feedback_models=false`, `ops/private`, user pin, tools and context now. Treat unknown privacy status as unsafe for private work; richer `trains_on_prompts` taxonomy is PART_07.

## 1. Hard-constraint filtering

Implement `router/policy.py` as a pure filter before any scoring/bandit logic. Input: models from registry/catalog, `ChatRequest`, `est_tokens`, config, tracker snapshot. Output: `(kept, dropped)` where every dropped entry has a stable reason code.

Check in this order; emit reason codes from a fixed vocabulary:

1. `provider_disabled` / `model_disabled` — enabled provider and model only.
2. `local_only_blocked` — `mode.local_only` true and provider is not local (`mock`, `ollama`, loopback/`localhost` base URL as in `policy.py:160-164`).
3. `free_only_blocked` / `paid_consent_missing` — `mode.free_only` excludes paid; default config is free-only. Full budget/consent gate is PART_07; PART_05 must never call paid under defaults.
4. `feedback_model_blocked` — `allow_feedback_models=false` and `model.feedback_possible` true; `ops/private` always local-only.
5. `tools_unsupported` — `request.tools` present and model lacks tool support.
6. `context_overflow` — `est_tokens + output_reserve_tokens + safety_margin > context_window`; unknown `context_window` is `context_unknown`, fail closed under config `router.unknown_context_fail_closed`.
7. `quota_unavailable` / `quota_exhausted` / `retry_after` / `expired` — use `tracker.can_serve(...)`, never hardcoded limits; keep its `reason` and `retry_at` in explain. If `quota.fail_closed` and state is unknown, drop with `quota_unknown_fail_closed`.
8. `user_pin_blocked` — exact model requests still pass all filters; pinning never bypasses hard constraints.

Invariants for tests:

- `kept ∩ dropped == ∅` and `kept ∪ dropped == candidate_universe`.
- Sorting is deterministic by `(provider, model)` before scoring; ties broken by config-ordered keys only.
- No score, prior, bandit sample or preference can move a dropped model into `kept`.
- Reason strings carry only codes, model IDs, numeric bounds and UTC times; no prompt text, keys or secret values.

## 2. Classifier: rules then embedding prototypes

Partition labels must follow `plan/PART_05.md:27-33`: `debug`, `refactor`, `boilerplate`, `tests`, `docs`, `architecture`, `ui`, `devops`, `data`, `other`. Existing `TaskType` values in `classifier.py:10-17` are a compatibility layer; suggest mapping `test_fix→tests`, `code_edit→refactor`, `analysis→debug`, `documentation→docs`, `planning→architecture`, `unknown→other`, keeping the old `as_dict()` shape until callers migrate.

Stage 1 rules (no network, no new deps): regex keywords, file extensions, tool context, explicit `ops/` aliases. Return first high-confidence rule match plus matched rule ID. Confidence is config-driven, e.g. rule base `0.65`, tool bonus `0.15`, cap `0.95`.

Stage 2 prototypes using `src/ops/index/embed.py`:

- For each label `k`, build `c_k = normalize(Σ_i hash_embedding(text_i))` over the 20 labelled prompts (or curated config prototypes).
- For query embedding `e`, `s_k = cosine(e, c_k)` from `embed.py:31-34`.
- Predict `argmax_k s_k`; confidence from margin `m = s_1 - s_2`: `conf = clip(0.5 + m / (2 * tau), 0, 1)`, with `tau` in config (suggested `0.2`, UNKNOWN optimal value).
- If `max(conf, rule_conf) < classifier.min_confidence`, return `other` and record `low_confidence`.
- Rule wins over embedding only when `rule_conf >= classifier.rule_threshold`; otherwise take the higher-confidence of rule vs prototype. Hash embedding is 64-d bag-of-words with collisions (`embed.py:10-28`), so never treat it as authority for privacy/quota decisions.

Report accuracy and confusion matrix on `inputs/day05_inputs.md`'s 20 labelled prompts; freeze prompts and hash the file before tuning. Log only `task_type`, `confidence`, rule IDs and source stage.

## 3. Scoring formula

Use normalized terms in `[0,1]` and return every term in `ScoreBreakdown` for explain. Default starting weights from `plan/PART_05.md:14`: `prior=0.2`, `fit=0.3`, `quota=0.2`, `latency=0.1`, `cost=0.1`, `pref=0.1`. Add `expiry` and `explore` to config; exact values UNKNOWN, suggested `0.15` and `0.10`.

```
clip(x) = max(0.0, min(1.0, x))
sigmoid(z) = 1 / (1 + exp(-z))

quota_pressure(m) = clip((used_today / max(limit_today, 1)) ** 2
                         * (1 + 1 / (1 + max(0, seconds_to_reset) / 3600)))

expiry_urgency(m) = 0 if expires_at is None else
                    clip((remaining / max(total, 1))
                         * (24 / (max(0, hours_until_expiry) + 1)))

norm_latency = clip(latency_ms / max_latency_ms_config)
norm_cost    = 0.0 for free/local; UNKNOWN for paid (paid excluded under defaults)
score = W.prior * prior
      + W.fit * fit
      - W.quota * quota_pressure
      - W.latency * norm_latency
      - W.cost * norm_cost
      + W.pref * preference_bonus
      + W.expiry * expiry_urgency
      + W.explore * thompson_sample
```

Source formulas: `plan/OPS_PROMPT_PLAN.md:1284-1314`. `fit` is calibrated `P(success)` or bandit posterior mean; `prior` is `Priors.get(task_type, model)`; `preference_bonus` comes from config/project profile and is clipped to `[-1,1]`. Missing numeric fields produce `UNKNOWN` reasons and neutral/zero terms, never `NaN` or fabricated limits. Prior nudge stays capped/tie-only (`scoring.py:44-55`, `part03_priors_scheduling.md:32-36`) and cannot override filters.

Expiry urgency spends quota that would otherwise vanish, but must be capped by remaining feasibility; with no deadline in `inputs/day04_inputs.md`, do not claim a finish-time guarantee. Deadline-aware use belongs to PART_07.

## 4. Thompson sampling and cold-start priors

Per `(task_type, model)` keep Beta sufficient statistics:

```
alpha = alpha0 + successes
beta  = beta0 + failures
sample = rng.betavariate(alpha, beta)   # stdlib Random(seed)
reward = 1 if verifier passed else 0
```

This is the Bernoulli probability-matching algorithm in the NeurIPS paper. Use per-task independent RNGs when running simulations so changing one arm does not shift all later draws. Persist stats in the existing store under `storage/` plus seed/version metadata; no global mutable state.

Cold start:

- If a benchmark prior `p` exists, `alpha0 = prior_k * p + 1`, `beta0 = prior_k * (1 - p) + 1`; if absent, `p = bandit.default_success` (suggested `0.5`) and `prior_k` (suggested `10`) from config. Exact values UNKNOWN; do not hardcode.
- `Beta(1,1)` is the neutral baseline; `prior_k` controls how strongly benchmarks resist early feedback. Record the prior source/version in explain.
- Update only on real verifier outcome from this run; parse failures, empty/garbled output and timeouts count as failures because quota was consumed. Partial credit policy is UNKNOWN and should stay config-gated/off by default.
- Avoid stale posteriors after model/version changes: key stats by model ID + config/prior version or decay old counts per config.

## 5. Optional logistic / Platt calibration

Optional/cuttable; keep bandit if cut. Implement with stdlib only.

- Logistic success model: `p_raw = sigmoid(b + Σ_j w_j x_j)`, features `x_j` from prior, bandit mean, classifier confidence, quota headroom and task-type indicators. Train by seeded SGD on verifier labels; clip gradients and weights from config; deterministic shuffling with seeded `Random`.
- Platt: `p_cal = sigmoid(A * logit(p_raw) + B)`, fit `A,B` by NLL on a held-out calibration split (grid or small Newton/coordinate search). `T>1` temperature scaling is the one-parameter special case; keep `A>0` for monotone ranking.
- Isotonic/PAVA is optional and should be enabled only with enough samples (~1000 per scikit-learn docs); with 20 prompts or small mock runs prefer Platt or no calibration.
- Metrics: Brier `mean((p-y)^2)`, log loss and binned ECE by task type; compare before/after. PART_07 owns full reliability diagrams/analysis; PART_05 only supplies deterministic predictions and split metadata.

## 6. Cascade L0–L3

| Level | Pool | Entry rule |
|---|---|---|
| L0 | local/small models | First for `boilerplate`, `tests`, `docs`, `rename`, `format`; must pass all hard filters. |
| L1 | free mid-tier | L0 verifier failure x2, parse failure x2, empty/garbled output, or low predicted success. |
| L2 | strongest free | Same escalation from L1; prefer when classifier confidence is high for hard labels (`debug`, `architecture`). |
| L3 | paid | Only if full gate allows and explicit consent exists; disabled under current defaults. |

Thresholds (`max_failures`, `low_success_cutoff`, `max_attempts`, `max_steps`) are config. Every escalation writes a step record with `from_level`, `to_level`, reason codes and the verifier outcome; never loop back to a lower level in one request. `free_only`/`local_only` make L3 unreachable in tests and mock runs. Verifier itself follows `verifier/runner.py` allow-list, timeout, cwd confinement and output cap; never execute commands found in uploaded files.

## 7. Seeded evaluation and metrics

Simulation harness: freeze a task/outcome matrix, choose budgets (e.g. 25/50/100/200 request units), injectable clock with reset/expiry events, fixed seeds, and policies `always_strongest_free`, `cheapest_first`, `round_robin`, `fixed_order`, `greedy_posterior`, `thompson`, `ops_full`, plus ablations (`no_prior`, `no_quota_pressure`, `no_expiry`, `no_embedding`, `no_cascade`).

- Cumulative regret: `R(T) = Σ_t (p_best(task_t) - p_chosen(task_t))`; report normalized `R(T)/T`.
- Tasks per quota: `completed_tasks / quota_units`; report request units and token units separately if both simulated. Include reset boundaries and expiry loss.
- Also report classifier accuracy/confusion, escalation count, switch count, Brier/ECE, and wall time. Save seed, config hash, outcome hash, Python version and all metrics as JSON/CSV.
- Acceptance from `plan/PART_05.md:78`: bandit must beat round-robin and fixed-order on tasks-per-quota; record numbers for multiple seeds, not one lucky run. Use paired comparisons by seed and report mean/median/range.
- Determinism tests: same seed + config + inputs ⇒ identical choices, samples, metrics and explain JSON (timestamps aside).

## 8. Risks and mitigations

- Mock overfitting: synthetic prompts/outcome matrices can encode the router's assumptions. Freeze/hash the suite, use multiple seeds, paired ablations and report confidence ranges; do not hand-tune on a single run.
- Bandit reward mismatch: verifier pass is a proxy for user value. Keep reward definition in config, count failed attempts honestly, and separate verifier failure from provider/network failure in explain.
- Hash embedding collisions: 64 buckets and whitespace tokens lose semantics. Keep rules first, expose low-confidence as `other`, and measure confusion matrix before enabling stage 2.
- Prior leakage/overfit: calibration must use a held-out split; benchmark priors use credibility/recency/quality from `priors.yaml` with provenance, never a 0.5 filler for missing data.
- Non-stationary models/limits: version bandit keys and prior snapshots; stale or unknown quota/expiry stays `UNKNOWN` rather than guessed.
- Privacy/cost scope: PART_05 only enforces existing flags; do not claim full privacy or spend safety before PART_07.

## 9. Test checklist (stdlib + pytest + existing fixtures)

1. Hard-constraint table: every drop reason; pin/tracker/tool/context/feedback/free/local cases; L3 unreachable with defaults.
2. Scoring: term contributions sum to total; monotonic in `-W.quota`, `+W.expiry`; prior cap/tie band; NaN/inf and missing fields handled.
3. Classifier: rule precedence, prototype argmax and margin confidence, ties → `other`, deterministic output, no raw prompt in reasons.
4. Bandit: seeded repeatability, Beta posterior update, cold-start prior conversion, 3-arm q=0.3/0.6/0.9 × 1000-task convergence and regret record.
5. Calibration: sigmoid monotonic/clipped, Platt fit deterministic on synthetic held-out data, Brier/ECE computed; isotonic disabled by default.
6. Cascade: L0→L1→L2 triggers, failure-count thresholds, no loop, `free_only` excludes L3, escalation logs step/explain records.
7. Evaluation: metrics match hand-computed tiny example; seeded replay reproducible; ablation toggles change only intended terms.
