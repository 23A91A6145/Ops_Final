# PART_03 priors, provenance and collector research

Date: 2026-11-30. Scope: `router/priors.py` design, quota counter invariants, and the disabled-by-default data collector. Facts below are from official docs/specs/papers or the local code; each has an exact URL or file reference.

## 1. Normalising benchmark scores to 0..1

- Hugging Face Open LLM Leaderboard normalises with `(value - lower_bound) / (higher_bound - lower_bound)`; the lower bound is the random-guess baseline (e.g. GPQA has 4 choices → 0.25), scores below the baseline are clamped to 0, and subtasks are normalised individually then averaged. Source: `https://huggingface.co/docs/leaderboards/main/open_llm_leaderboard/normalization`
- LiveCodeBench reports Pass@1 as `total_correct / total_attempts`, so it is already in [0,1]. It uses problem release dates ("scrolling over time") to reduce contamination. Sources: `https://huggingface.co/blog/leaderboard-livecodebench` and `https://livecodebench.github.io/leaderboard.html`
- SWE-bench Verified is a 500-task, human-validated split (`https://www.swebench.com/`), but OpenAI stopped reporting it in Feb 2026 because of flawed tests (59.4% of an audited failing subset) and training exposure, and now recommends SWE-bench Pro. Source: `https://openai.com/index/why-we-no-longer-evaluate-swe-bench-verified/`
- SWE-bench Pro V2 uses 642 tasks, network-locked agent runs and a separate private split; public/private gaps (~17.8% for one model) mean public scores are upper bounds. Source: `https://labs.scale.com/blog/swe-bench-pro-v2`
- Rule for Ops: store raw score, unit, lower/higher bound, task-set size and normalisation method in provenance; convert percent scores by `/100`; clamp to [0,1]; a missing score is "no datum", not 0.

## 2. Source credibility weights

- GRADE grades a *body of evidence* as high / moderate / low / very low certainty, downgrading for risk of bias, imprecision, inconsistency, indirectness and publication bias. Source: `https://book.gradepro.org/guideline/overview-of-the-grade-approach` and `https://www.gradeworkinggroup.org/`
- W3C PROV-O models `Entity`, `Activity`, `Agent`, `wasGeneratedBy`, `wasDerivedFrom`, `hadPrimarySource`, `wasAttributedTo` and start/end times; prefer primary sources and record derivation. Source: `https://www.w3.org/TR/prov-o/`
- Local schema already carries `sources.trust_level`, `sources.confidence`, `datums.quality`, `snapshots.raw_hash` and `parser_version` (`data_hub/schema.sql:1-40`).
- Recommended mapping (multiplicative weight in priors): official dataset/leaderboard or official provider docs = 1.0; peer-reviewed paper/official technical report = 0.7; independent third-party evaluation = 0.4; vendor marketing/aggregator = 0.2; unsourced or robots-blocked = excluded. Two reports from the same publisher count as one independent source.

## 3. Recency decay, 60-day half-life

- pandas defines half-life decay as `alpha = 1 - exp(-ln(2)/halflife)` and time-based weights that halve over a timedelta. Source: `https://pandas.pydata.org/docs/reference/api/pandas.DataFrame.ewm.html`
- Equivalent per-datum form: `recency = 0.5 ** (age_days / 60)`. At 0/60/120/180 days that is 1.0/0.5/0.25/0.125. Reject future `observed_at` dates; clamp age at 0.
- Effective datum weight: `credibility × recency × datums.quality`, then divide by the sum of weights for the (task_type, model) group. Record the formula version and each input weight in `priors.yaml`.

## 4. Minimum-sample thresholds

- NIST: the normal approximation to a binomial proportion needs `N > 30` and `min(N·p, N·(1-p)) >= 5`; required sample size for precision δ is `N >= ((z·sqrt(p(1-p)) + z·sqrt(p1(1-p1))) / δ)^2`. Sources: `https://www.itl.nist.gov/div898/handbook/prc/section2/prc24.htm` and `https://www.itl.nist.gov/div898/handbook/prc/section2/prc242.htm`
- Practical precedent (secondary; site returned HTTP 525 during verification): BasedAGI shows "insufficient data" rather than a neutral score and requires at least two independent publishers within 30 days for broad winners. Source: `https://www.basedagi.org/methodology`
- Recommended gate per (task_type, model): exclude a prior unless there are >= 2 distinct `source_id`s, at least one datum documents `N >= 30`, and where pass counts exist both successes and failures are >= 5. Below threshold emit no prior with reason `insufficient_samples` (never a 0.5 filler).

## 5. Tie-breaker-only priors with capped weight

- Current Ops scoring already ranks on `model.quality * 2.0` plus free/tools/alias bonuses, then latency, and hard-filters on privacy, tools, quota and mode (`src/ops/router/policy.py:85-137`). Priors must not change eligibility, only order near-equal candidates.
- Recommended: compute prior `p` in [0,1], apply `(p - 0.5) * 2 * priors.max_score_effect` with `max_score_effect = 0.05`, and only to candidates within `tie_epsilon = 0.05` of the best base score. Exact model requests (`policy.py:57-64`) bypass priors.
- Cap is a config value, not code constant; every routing decision still writes an `explain` record (per `AGENTS.md` rule 8) naming the prior inputs used.

## 6. Provenance

- Map Ops fields to PROV-O: `sources` = Agent/primary source, `snapshots` = Activity+Entity, `datums` = derived Entity, `ingestion_runs` = Activity with start/end. Use `http://www.w3.org/ns/prov#` terms (`wasGeneratedBy`, `hadPrimarySource`, `wasAttributedTo`) in the JSON `datums.provenance` blob.
- Every `priors.yaml` entry should include `task_type`, `model`, normalised value, method version, generated_at, and `inputs: [{datum_id, source_id, url, observed_at, credibility, recency, quality, weight}]`.
- Staleness defaults: limits 14 days (PART_03 T-3.1), price 7 days, news 30 days, benchmarks 90 days; `ops hub stale` lists anything over threshold, and limit page hash changes alert a human rather than auto-trusting parsed text.

## 7. Scheduled collector

- APScheduler 3.x: use `BackgroundScheduler` + `ThreadPoolExecutor` (default 10 workers; cap to 2), UTC timezone, `interval` triggers with `jitter` seconds (added in 3.5.0), `max_instances=1`, `coalesce=True`, and a bounded `misfire_grace_time`. Sources: `https://apscheduler.readthedocs.io/en/3.x/userguide.html`, `https://apscheduler.readthedocs.io/en/3.x/modules/triggers/interval.html`, `https://apscheduler.readthedocs.io/en/3.x/versionhistory.html`
- Persistent job stores need explicit job IDs + `replace_existing=True`, and job callables/args must be serialisable; for one laptop a MemoryJobStore is enough because results live in `ingestion_runs`. Source: same user guide.
- APScheduler 4.x differs: `add_schedule()`, schedule-level `max_jitter`, `CoalescePolicy.latest`, `max_running_jobs`; jitter moved off triggers, cron weekday numbering changed, and `IntervalTrigger` starts immediately. Sources: `https://apscheduler.readthedocs.io/en/master/migration.html` and `https://apscheduler.readthedocs.io/en/master/api.html`
- Backoff: AWS full jitter is `delay = random(0, min(cap, base * 2**attempt))`; jittered backoff cut client work by >50% at 100 contenders vs plain backoff. AWS also recommends jitter on *all* periodic timers, with consistent per-host jitter for schedules and random jitter only for retries. Sources: `https://aws.amazon.com/blogs/architecture/exponential-backoff-and-jitter/` and `https://aws.amazon.com/builders-library/timeouts-retries-and-backoff-with-jitter/`
- RFC 9110: `Retry-After` may be seconds or an HTTP date and is a minimum wait. Source: `https://www.rfc-editor.org/rfc/rfc9110.html#section-10.2.3`; local parser already caps delays at 86400s (`src/ops/quota/headers.py:9,78-91`).
- robots.txt: RFC 9309 says crawlers MUST follow parseable rules, cache robots.txt no longer than 24h (unless unreachable), MUST assume complete disallow on 5xx/network failure, MAY access on 4xx, use a case-insensitive product token that is a substring of the User-Agent, and parse at least 500 KiB. Source: `https://www.rfc-editor.org/rfc/rfc9309.html`
- Python stdlib `urllib.robotparser` gives `can_fetch()`, `crawl_delay()`, `request_rate()`, `mtime()` for per-domain politeness. Source: `https://docs.python.org/3/library/urllib.robotparser.html`
- Caching: RFC 9111 validation uses `ETag`/`If-None-Match` and `Last-Modified`/`If-Modified-Since`; a 304 should not create a new datum, only refresh snapshot metadata. Source: `https://www.rfc-editor.org/rfc/rfc9111.html`
- Run reports: one row per run in `ingestion_runs` (`run_id`, `started_at`, `finished_at`, `collector`, `status`, `items_seen`, `items_written`, `error`) at `data_hub/schema.sql:87-96`, plus a JSONL line in `.ops/logs/collector.jsonl`. Never log keys or full fetched article text.

## 8. Property tests for quota counters

- Hypothesis `@given` generates ~100 examples by default and shrinks failures; `st.integers(min_value=...)`, `st.floats(allow_nan=False, allow_infinity=False)`, `st.composite`, `.filter()`/`assume()` cover bounded inputs. Source: `https://hypothesis.readthedocs.io/en/latest/quickstart.html` and `https://hypothesis.readthedocs.io/en/latest/reference/strategies.html`
- For stateful counters use `RuleBasedStateMachine` with `@rule`, `@invariant` (checked after every step), `@precondition`, and `Bundle`s; failures print a replayable step program. Source: `https://hypothesis.readthedocs.io/en/latest/stateful.html`
- Properties to assert against `QuotaTracker` (`src/ops/quota/tracker.py:24-114`): counters never negative; UTC day counter resets exactly at midnight with an injected clock; minute counter resets at `now - minute_start >= 60`; `block(seconds >= 0)` sets `blocked_until >= now` and blocks `can_use`; `Retry-After` never yields a negative or >86400s wait; `header_remaining_requests <= 0` blocks until `header_reset_at`; `snapshot()` always reports a reason.
- Known gaps vs PART_03 T-3.2: state is in-memory only (no `usage` persistence), and TPM/TPD/concurrency are stored in `LimitRule` but not enforced by `can_use`. Note as risks; do not fix in this research task.

## Recommended defaults (solo Ubuntu, 16 GB RAM / 512 GB SSD)

| Setting | Default | Why |
|---|---|---|
| `priors.half_life_days` | 60 | Task requirement; 0.5 weight at 60 days |
| `priors.min_distinct_sources` | 2 | Avoid single-publisher dominance |
| `priors.min_tasks` | 30 | NIST normal-approximation floor |
| `priors.max_score_effect` | 0.05 | Capped tie-breaker only |
| `priors.tie_epsilon` | 0.05 | Only near-equal candidates reorder |
| `priors.stale_days` | 90 | Benchmarks move slowly; alert, don't auto-trust |
| `collector.enabled` | `false` | Opt-in only via `ops hub schedule on` |
| `collector.executor` | `ThreadPoolExecutor(2)` | 2 workers; one job at a time per task (`max_instances=1`) |
| `collector.timezone` / `misfire_grace_time` / `coalesce` | `UTC` / `300s` / `true` | Avoid duplicate catch-up runs after laptop sleep |
| Intervals | catalog 24h, limits 24h, price 12h, bench 7d, news 6h | Low volume, fresh enough for a single user |
| Jitter | 10% of interval, capped 60–300s | Spread periodic load (AWS guidance) |
| Per-domain limit | 1 req / 5s, burst 2, max 2 concurrent | Conservative; honour `crawl_delay`/`request_rate` when present |
| Retries | max 5, base 1s, cap 300s, full jitter, honour `Retry-After` | Standard bounded retry pattern |
| robots.txt | cache <=24h, parse 512 KiB, UA `OpsCollector/0.1 (local Ops data hub)` | RFC 9309 compliance |
| HTTP fetch | connect 5s / read 15s, conditional GET, snapshot hash | Cache without re-downloading unchanged pages |
| Run report | `ingestion_runs` row + `.ops/logs/collector.jsonl` | Durable and human-readable |
| Property tests | `max_examples=100`, `stateful_step_count=20` | Fast on 16 GB laptop; add `hypothesis>=6` to dev extras with that rationale |

## Decision for Ops

1. Add `hypothesis` to dev extras only; keep APScheduler out of the gateway process and pin `apscheduler>=3.10,<4` when implementing T-3.6 (3.x matches the documented `jitter`, `coalesce` and `max_instances` knobs; note 4.x migration in code comments only when upgrading).
2. In `router/priors.py`, normalise to [0,1] using explicit bounds, weight by `credibility × 0.5^(age/60) × quality`, gate on >=2 sources and >=30 tasks, and apply a <=0.05 score nudge only inside a 0.05 tie band; never override hard filters.
3. Every prior and datum carries `source_id`, URL, observed/verified dates, confidence and formula version; staleness alerts humans instead of auto-refreshing limits.
4. Collector stays disabled by default with per-domain throttling, robots.txt checks, full-jitter retries, coalesced jobs and one run-report row per invocation; quota counter properties are tested with Hypothesis state machines, with persistence/concurrency gaps tracked separately.
