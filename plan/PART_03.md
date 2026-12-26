# PART 03 — Day 3: Quota Engine and Data Hub (Collection from Many Sources)

## 0. Snapshot
- **Goal:** Ops knows what every provider/model allows, how much is left, when it resets/expires, and it ingests catalogue, limit, price, benchmark and news data with provenance.
- **You will have:** quota tracker, limits registry, usage store, ingestion pipelines (scheduled), provenance viewer CLI, first priors file, and your first dogfooding session (OpenCode → Ops).
- **Experience:** this day shows why free tiers are hard. You will spend time reading docs; that is the product's moat (accurate, fresh data).
- **Business track:** the Data Hub is an asset you can describe to investors: "the freshest map of free/cheap coding-model limits".

## 1. Your inputs (`inputs/day03_inputs.md`)
| Input | Where | How | When |
|---|---|---|---|
| Limits for each provider you use | provider docs/console | fill `data_hub/seed/limits.yaml` with value + URL + date | 08:30–10:00 |
| Benchmark sources you trust | official leaderboards/papers | list 5–8 with URL + what they measure | 10:00 |
| News/RSS feeds | provider blogs, official changelogs | list 8–12 feed URLs | 10:30 |
| Allow-list of doc domains | you | for the Researcher agent later | 11:00 |
| Observed 429 headers | your Day 2 logs | sanitise and paste | morning |

## 2. Tasks

### T-3.1 Limits registry (YAML-driven)
```
Implement quota/limits.py: load data_hub/seed/limits.yaml into the limits table. Fields:
provider, model (or "*"), rpm, rpd, tpm, tpd, concurrency, reset_rule (utc_midnight |
rolling_24h | rolling_minute | custom), expires_at, source_url, verified_on, confidence.
Validate; warn when verified_on is older than 14 days.
```

### T-3.2 Quota tracker
```
Implement quota/tracker.py with an injectable clock: token buckets (RPM/TPM), daily
counters with reset rules, concurrency semaphore, trial expiry, and:
can_serve(model, est_tokens)->(ok, reason, retry_at), record_usage(...),
update_from_headers(provider, headers), on_429(retry_after), remaining(model).
Persist to usage table; survive restarts. Property tests: counters never negative;
resets exactly at boundaries; 429 sets retry_at.
```
Accept: simulate day boundary, rolling windows, and a header-driven update.

### T-3.3 Data Hub pipelines (official sources only)
Build five small ingesters; each is a CLI command and a scheduled job:
1. `ops hub catalog` — provider model lists (from Day 2 catalogue) → datums(kind=model).
2. `ops hub limits` — seed + diff alert when official page text changes (store hash; alert human to review; do not auto-parse legal text blindly).
3. `ops hub price` — OpenRouter/Zen pricing endpoints where official.
4. `ops hub bench` — import benchmark scores from official datasets/leaderboards or papers via CSV/JSON files you curate; normalise to 0..1; store `source`, `date`.
5. `ops hub news` — RSS ingest (official feeds) → dedupe → tag (model release, deprecation, limit change, outage) → store excerpts as short summaries only.
Prompt (per pipeline):
```
Implement data_hub/ingest/<name>.py following data_hub/README.md. Respect robots.txt
and rate limits, set a descriptive User-Agent, cache responses, store snapshot hash,
write datums with provenance (source_id, fetched_at, confidence). Never store full
copyrighted articles; store title, URL, date and a short summary. Tests with fixtures.
```

### T-3.4 Priors builder
```
Implement router/priors.py: combine benchmark datums into priors per (task_type, model):
weighted average with source credibility, recency decay (half-life 60 days), and
minimum-sample thresholds. Output priors.yaml with provenance. Priors are tie-breakers
only; cap their total weight in config.
```

### T-3.5 Provenance viewer
`ops hub show <model>` prints: limits, price, priors, last news items, each with source URL, date, confidence. `ops hub stale` lists items older than thresholds.

### T-3.6 Data-collector agent (scheduled, rate-limited)
```
Implement agents/collector.py: a scheduler (APScheduler or cron-like loop) that runs the
ingesters at configured intervals with jitter, backs off on errors, never exceeds
per-domain rate limits, and writes a run report (success/fail counts) to MEMORY-style
log files. Disabled by default; enabled with `ops hub schedule on`.
```

### T-3.7 First dogfooding session
Point OpenCode at `ops/auto` and use it for T-3.1..T-3.6 where possible. Log every time you had to switch manually to `docs/stall_log.md`.

## 3. Acceptance
- [ ] `ops quota` shows remaining per model and next reset
- [ ] 429 with Retry-After blocks that model until retry time and the gateway routes elsewhere
- [ ] All five ingesters run on fixtures; at least catalog, limits, bench, news run live
- [ ] `ops hub show <model>` displays provenance for every datum
- [ ] Priors file generated with sources and dates
- [ ] Dogfooding started and logged

## 4. Time budget
Limits registry 1h · tracker 2.5h · ingesters 3h · priors/viewer 1h · collector/dogfood 1h · ritual 0.5h.

## 5. Cut rules and risks
- Cut order: price ingester → news ingester (keep stub) → scheduled collector.
- Never cut: tracker, limits registry, provenance fields.
- Risk: legal/ToS issues when collecting data. Use official APIs, RSS, datasets, and manual curation. Do not scrape sites that forbid it.
- Risk: stale limits. Alert, don't auto-trust.

## 6. Handoff to Day 4
Fill `inputs/day04_inputs.md` with 3 sample projects (a Python lib, a JS web app, a docs-heavy repo) and 5 sample upload files (zip, pdf, docx, md, csv) for extraction tests.
