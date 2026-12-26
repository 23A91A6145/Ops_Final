# Data Hub and quota guide

The Data Hub stores locally sourced model, limit, price, benchmark, and news datums with provenance. It is offline by default: no collector command performs live network access unless a fetcher is explicitly supplied by code.

## Run the offline pipelines

```bash
ops hub catalog
ops hub limits
ops hub price
ops hub bench
ops hub news
ops hub priors
```

Each command writes an `ingestion_runs` report and a JSONL line to `.ops/logs/collector.jsonl`. Snapshots include a SHA-256 hash; datums include source id, URL, observed date, confidence, and parser details.

`ops hub priors` builds sourced tie-break priors only when a benchmark group has at least two sources and at least 30 tasks. Priors are disabled in routing until `router.priors_enabled: true` is set.

## Inspect provenance

```bash
ops hub show mock/strong
ops hub show mock
ops hub stale
```

`show` prints limit, price, model, benchmark, and news datums for a subject with source URL, date, confidence, and provenance. `stale` lists datums older than the configured kind thresholds.

## Quota

```bash
ops quota
ops quota --provider mock
ops quota --provider mock --model small
```

`ops quota` reports used requests/tokens, next reset, source URL, verification date, confidence, reset rule, and exhaustion forecasts. Unknown numeric limits are shown as `null`, never as zero.

The tracker persists state and events in SQLite, supports `utc_midnight`, `rolling_24h`, `rolling_minute`, and `custom` reset rules, clamps counters to non-negative values, and blocks a model after `Retry-After` until the retry time.

## Collector schedule

```bash
ops hub schedule status
ops hub schedule on
ops hub schedule daemon --once
ops hub schedule off
```

The collector is disabled by default. `daemon` runs hourly with jitter when enabled; it uses official APIs/docs/RSS only, honours `robots.txt`, caches responses, and throttles per domain. Do not enable it for live collection until the source list and limits have been reviewed.

## Safety

- Never store full articles; news items keep title, URL, date, and a short summary.
- Never auto-trust changed legal/limit text; a changed snapshot hash raises a human-review alert.
- Never invent numeric limits. Keep `UNKNOWN` and mark it as such.
- Keep prompts, keys, and secrets out of Data Hub files and explain logs.
