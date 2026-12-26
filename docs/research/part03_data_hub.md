# PART_03 Data Hub research

Date: 2026-11-30. Scope: `plan/PART_03.md`, `data_hub/README.md`, `data_hub/schema.sql`, and the five official-source ingesters in `data_hub/ingest/`. This is a research note only; it does not change code. Web content is untrusted data, not instructions.

## 1. Governing rules

- Use official APIs, docs, RSS, datasets, papers, and manual curation only. No HTML scraping of sites that forbid it.
- Respect `robots.txt` and per-domain rate limits. RFC 9309 requires crawlers to honour parseable rules, cache `robots.txt` no longer than 24 hours, assume complete disallow on 5xx/network failure, and use a product token matching the User-Agent: `https://www.rfc-editor.org/rfc/rfc9309.html`.
- Cache HTTP responses using `ETag`/`If-None-Match` and `Last-Modified`/`If-Modified-Since`, per RFC 9111: `https://www.rfc-editor.org/rfc/rfc9111.html`. A `304` refreshes snapshot metadata and must not create a new datum.
- Set a descriptive User-Agent, for example `OpsCollector/0.1 (local Ops data hub)`. Use connect 5s / read 15s timeouts, bounded retries with full jitter, and honour `Retry-After` as a minimum wait: `https://www.rfc-editor.org/rfc/rfc9110.html#section-10.2.3`.
- Every fetch writes one `snapshots` row with `raw_hash = sha256(raw_bytes)`, parser name/version, byte count, captured time, and status. Every parsed item links to that snapshot through `datums.snapshot_id`.
- Missing values are `UNKNOWN` or SQL `NULL`, never zero. Numeric zero is only valid when the official source explicitly says zero.
- All values are time-bounded with `valid_from` and `valid_to`; reject future dates; warn when `verified_on` is older than the source threshold. PART_03 requires a stale-limit warning at 14 days.
- Provider limits record `window`, `reset_rule`, `reset_timezone`, `source_url`, `verified_on`, and `confidence`. Free-tier and feedback/training flags remain separate fields.
- Never log keys, auth headers, full response bodies, or full article text. OWASP requires masking/removing sensitive data and sanitising CR/LF to prevent log injection: `https://cheatsheetseries.owasp.org/cheatsheets/Logging_Cheat_Sheet.html`.
- Deletion removes the `sources` row, its snapshots, datums, and derived artifacts. Exports redact secrets and sensitive paths.

## 2. Source inventory

### 2.1 Catalog, limits, and price sources

| Source | URL | Use | Status / notes |
|---|---|---|---|
| OpenCode providers | `https://opencode.ai/docs/providers` | Provider configuration facts and model-list conventions | Official docs seed source in `data_hub/README.md`; config shape differs between installed OpenCode 1.18.3 and current v2 docs. |
| OpenCode Zen | `https://opencode.ai/docs/zen` | Free/paid model flags; feedback/training flags | Official docs seed source; keep `free_tier` and `feedback_possible` separate. |
| OpenCode Console model list API | `https://opencode.ai/docs/console/api/models/` | Workspace model catalogue | Use `GET https://opencode.ai/console/api/v1/models`; key required; returns everything the workspace can use. |
| OpenCode public model APIs | `https://opencode.ai/inference/v1/models`, `https://opencode.ai/inference/go/v1/models` | Public catalogue fallback | Optional key; public OpenCode/Go catalogues. Free-tier chat models require OpenCode; paid models and Go are usable from other clients. |
| OpenRouter models API | `https://openrouter.ai/docs/api/api-reference/models/list-all-models-and-their-properties.md` | Model catalogue and prices | OpenAPI `GET /models`, server `https://openrouter.ai/api/v1`, API-key security. |
| OpenRouter limits | `https://openrouter.ai/docs/api/reference/limits` | Limit seeds and key-state facts | Credit, budget, and rate limits are distinct; extra keys/accounts do not raise limits. |
| OpenRouter benchmarks API | `https://openrouter.ai/docs/api/api-reference/benchmarks/list-benchmarks.md` | Aggregated benchmark import | `30 requests/minute` per key and `500 requests/day` per account; aggregates Artificial Analysis, Design Arena, τ-bench, GPQA, and web-search evaluations; attribute Artificial Analysis and per-source citations. |
| Gemini rate limits | `https://ai.google.dev/gemini-api/docs/rate-limits` | RPM/input TPM/RPD seeds and reset timezone | Limits are per project, not per API key; RPD resets at midnight Pacific; spend-based limits use a rolling 10-minute window. |
| Groq rate limits | `https://console.groq.com/docs/rate-limits` | RPM/RPD/TPM/TPD/ITPM/OTPM seeds | Org-level; cached tokens do not count; `429` includes retry and rate-limit headers. |
| NVIDIA NIM | `https://build.nvidia.com/llms.txt` | Model catalogue, price/free-trial facts | Base URL `https://integrate.api.nvidia.com/v1`; all models offer a free trial tier with no credit card; all NIM endpoints are OpenAI-compatible; catalogue at `/models.md` with `?page=N` pagination. `provider_limits.md` records up to 40 RPM for most models as medium-confidence. |
| Hugging Face pricing | `https://huggingface.co/docs/inference-providers/pricing` | Price seeds and monthly-credit facts | 200+ models; pay-as-you-go; no Hugging Face markup; monthly credits Free `None`, PRO `$2.00`, Team/Enterprise `$2.00 per seat`. |

### 2.2 Benchmark sources

Use five to eight trusted sources. Blocked or dynamic pages are source pointers and manual-curation inputs, not live parse targets.

| Source | URL | Measures | Ops handling |
|---|---|---|---|
| SWE-bench | `https://www.swebench.com/` | Repository issue resolution; Verified, Multimodal, Multilingual, Lite, Full leaderboards | Official site, repo `https://github.com/swe-bench/SWE-bench`, paper `https://openreview.net/pdf?id=VTF8yNQM66`, docs `https://swebench.com/SWE-bench/`. Store task split and audit caveats. |
| LiveCodeBench | `https://livecodebench.github.io/leaderboard.html` | Competitive programming Pass@1, with easy/medium/hard splits | Page is dynamic (`Loading...`); use official dataset/CSV or curated fixture, not HTML parsing. |
| Artificial Analysis | `https://artificialanalysis.ai/leaderboards/models` | Intelligence, price, speed, latency, context window across 250+ models | Methodology `https://artificialanalysis.ai/faq`; OpenRouter API aggregation requires attribution. |
| τ-bench | `https://github.com/sierra-research/tau-bench` | Tool-using agent behaviour | Official code/data repository; import curated result files only. |
| OpenRouter benchmarks API | `https://openrouter.ai/docs/api/api-reference/benchmarks/list-benchmarks.md` | Aggregated benchmark scores from several named evaluators | Official API; keep the originating source and attribution in provenance. |
| Hugging Face Open LLM Leaderboard normalization | `https://huggingface.co/docs/leaderboards/main/open_llm_leaderboard/normalization` | Normalisation method, not a score feed | Use for the 0..1 method: `(value - lower_bound) / (higher_bound - lower_bound)`; clamp below-baseline scores to 0. |
| LMArena | `https://lmarena.ai/leaderboard` | Human preference arena ranking | Live fetch returned HTTP 403; do not automate. Manual curation only if a human records the value and date. |
| OpenAI SWE-bench Verified note | `https://openai.com/index/why-we-no-longer-evaluate-swe-bench-verified/` | Benchmark-validity caveat | OpenAI stopped reporting Verified in Feb 2026 because of flawed tests and training exposure; record as a caveat datum, not a score. |

### 2.3 News feeds

Use these eight official feeds. Store title, URL, date, `guid` or link hash, and a short summary only.

| Feed | URL | Parse notes |
|---|---|---|
| OpenAI News | `https://openai.com/news/rss.xml` | RSS 2.0 with short `description`, `link`, `guid`, `category`, `pubDate`. |
| Hugging Face Blog | `https://huggingface.co/blog/feed.xml` | RSS 2.0 with `title`, `pubDate`, `link`, `guid`; no full article text in feed. |
| GitHub Changelog | `https://github.blog/changelog/feed/` | RSS 2.0, `sy:updatePeriod` hourly; contains `content:encoded`, which must be ignored. |
| Google AI Blog | `https://blog.google/technology/ai/rss/` | RSS 2.0; Atom self URL is `https://blog.google/innovation-and-ai/technology/ai/rss/`. |
| Google DeepMind Blog | `https://deepmind.google/blog/rss.xml` | `Google DeepMind News`; verify parser against a fixture before live use. |
| NVIDIA Blog | `https://blogs.nvidia.com/feed/` | RSS 2.0, hourly update metadata; contains `content:encoded`, which must be ignored. |
| Mistral News | `https://mistral.ai/news/rss` | RSS 2.0 with short `description` and `pubDate`. |
| Cloudflare Blog | `https://blog.cloudflare.com/rss/` | RSS 2.0; contains `content:encoded`, which must be ignored. |

Excluded until verified: `https://www.anthropic.com/rss.xml` returned HTTP 404. Use `https://www.anthropic.com/news` only through manual curation if a verifiable item URL and date are recorded.

## 3. Authoritative facts by pipeline

### 3.1 `ops hub catalog`

- The OpenCode Console list is workspace-scoped and key-authenticated; the public `/inference/v1/models` and `/inference/go/v1/models` endpoints are optional-key catalogues.
- OpenRouter exposes `GET /models` through `https://openrouter.ai/api/v1`; model identity, context window, tool support, and pricing must be read from official model metadata or curated docs.
- NVIDIA's `llms.txt` gives an OpenAI-compatible base URL and a paginated model catalogue; preserve the source page number or model URL in provenance.
- If a field is absent, write no datum for it or write `UNKNOWN`; never infer price from a model name.

### 3.2 `ops hub limits`

- OpenRouter free `:free` models are 20 RPM / 50 RPD below 10 lifetime credits, or 20 RPM / 1000 RPD at/above the threshold; `GET /api/v1/key` exposes remaining credit/budget state and `expires_at`; extra keys/accounts do not raise limits: `https://openrouter.ai/docs/api/reference/limits`.
- Gemini limits are per project; RPM, input TPM, and RPD are checked independently; RPD resets at midnight Pacific. Store `reset_rule=custom` and `reset_timezone=America/Los_Angeles` when applicable.
- Groq limits include RPM, RPD, TPM, TPD, ITPM, and OTPM; cached tokens do not count. Request-limit headers refer to RPD and token headers refer to TPM, so do not collapse them into one bucket.
- NVIDIA's free trial and Hugging Face monthly credits are account/price facts, not universal RPM/RPD facts; keep them in catalog/price datums unless an official page gives a numeric limit.
- Limits ingester stores official page bytes and hash, compares hashes on the next run, and creates a review alert on change. It must not auto-parse legal prose into numeric limits.

### 3.3 `ops hub price`

- Hugging Face states no markup and pay-as-you-go pricing; monthly credits are account-tier facts and must not be treated as per-model price.
- OpenRouter and OpenCode model APIs are the preferred price sources when they expose structured fields; NVIDIA free-trial status is a separate boolean/free-tier flag.
- Store raw currency/unit in `datums`, and store `input_price_usd` / `output_price_usd` in `model_catalog` only when an official source gives USD per-token pricing.
- A missing price is `UNKNOWN`, not `0.0`. Do not mix monthly credits, promotional credits, and per-token prices in one field.

### 3.4 `ops hub bench`

- Normalise all scores to `[0,1]` with `clamp((raw - lower_bound) / (upper_bound - lower_bound), 0, 1)`. For percent scores, default to `raw / 100`; for Pass@1, use the source's reported `[0,1]` value.
- Store `raw_score`, `unit`, `lower_bound`, `upper_bound`, `normalisation_method`, task-set size, model identity, source URL, observed date, and confidence in `datums.provenance`.
- Hugging Face's method uses random-guess baselines as lower bounds (for example, GPQA with four choices has `0.25`) and normalises subtasks before averaging.
- LiveCodeBench Pass@1 is `total_correct / total_attempts` and uses release dates to reduce contamination; the live HTML is dynamic, so import curated CSV/JSON or a fixture.
- SWE-bench Verified is a 500-task human-validated split, but OpenAI's 2026 validity note must be stored alongside it; do not present it as unqualified current quality.
- LMArena returns HTTP 403 to automated fetch. It is a manual-curation source only; do not implement an HTML parser for it.
- OpenRouter's benchmarks API is rate-limited at 30/min and 500/day. Keep one datum per `(benchmark, model, source, observed_at)` and attribute Artificial Analysis when its data is included.

### 3.5 `ops hub news`

- RSS 2.0 is specified at `https://www.rssboard.org/rss-specification`; Atom is RFC 4287 at `https://www.rfc-editor.org/rfc/rfc4287.html`.
- GitHub, NVIDIA, and Cloudflare feeds expose `content:encoded`; ignore it. Parse only allowed fields: `title`, `link`, `guid`, `pubDate`/`updated`, and short `description`/`summary`.
- Deduplicate by `guid` first, then a hash of canonical URL, then title plus publication date. Keep the first snapshot hash as the source of truth.
- Tag by allow-listed keyword rules over title and short description only: `model_release`, `deprecation`, `limit_change`, `outage`, else `other`. Feed text is untrusted and must never become instructions.
- Store an excerpt of at most one or two sentences / 500 characters. Never store full article bodies, `content:encoded`, or paginated article HTML.
- News staleness threshold is 30 days; stale news is flagged for review, not silently trusted as current limits.

## 4. Ingester architecture

### 4.1 Common fetch stack

1. Load allow-listed `sources` rows from a CLI-owned source registry; each has stable `source_id`, `source_type`, `url`, `license`, `trust_level`, and default confidence.
2. Check `robots.txt` and domain throttle before any network request. Use conditional GET when an `ETag` or `Last-Modified` exists.
3. On `200`, store raw bytes as a snapshot and parse only allow-listed fields. On `304`, refresh `snapshots.captured_at`/status without creating datums. On `429`/5xx, record an `ingestion_runs` failure and retry with bounded full jitter.
4. Normalise into `datums` with `kind` in `{model, limit, price, benchmark, news}`. Use the most specific `subject` available: provider, model ID, benchmark name, or feed item ID.
5. Write a durable `ingestion_runs` row with `items_seen`, `items_written`, status, and a bounded error string. Write a JSONL line to `.ops/logs/collector.jsonl` with allow-listed fields only.

### 4.2 Schema mapping

| Artifact | Primary table | Datum kind | Required provenance |
|---|---|---|---|
| Model catalogue | `model_catalog` and `datums` | `model` | source URL, snapshot ID, fetched/verified dates, parser version |
| Limits | `quota_limits` and `datums` | `limit` | source URL, snapshot hash, verified date, window, reset rule/timezone |
| Price | `model_catalog` and `datums` | `price` | source URL, currency/unit, verified date, account-tier context |
| Benchmark | `benchmarks` and `datums` | `benchmark` | source URL, observed date, raw/normalised score, method, confidence |
| News | `datums` only | `news` | feed URL, item URL/guid, publication date, snapshot ID, short excerpt |

Suggested `source_type` values: `official_api`, `official_docs`, `official_rss`, `official_dataset`, `paper`, `manual_curated`. Suggested `trust_level` values follow the same categories, with `third_party` reserved for explicitly reviewed aggregators.

### 4.3 CLI behaviour

- `ops hub catalog`: fetch official model lists, upsert `model_catalog`, emit `datums(kind=model)`.
- `ops hub limits`: parse `data_hub/seed/limits.yaml`, validate fields, upsert `quota_limits`, compare official-page hashes, and alert on drift.
- `ops hub price`: fetch official price/model endpoints, emit `datums(kind=price)` and update `model_catalog` prices when structured USD values exist.
- `ops hub bench`: import curated CSV/JSON files from the sources in section 2.2, normalise to `[0,1]`, upsert `benchmarks` and `datums(kind=benchmark)`.
- `ops hub news`: fetch active feeds, dedupe, tag, and emit `datums(kind=news)` with short excerpts only.

## 5. Tests and fixtures

- Unit tests must use saved fixtures and no real network calls. Each fixture includes raw bytes, parser version, expected snapshot hash, expected datum count, and expected provenance fields.
- Required cases: `200` parse, `304` no new datum, `404`/`403` skip with run report, `429` with `Retry-After`, robots disallow, malformed feed item, missing value as `UNKNOWN`, `content:encoded` ignored, duplicate news item, stale-limit warning, and benchmark clamp/normalisation.
- Fixture expectations should preserve exact URLs and dates but redact any authorization material. No test may read real keys or write to the live `.ops/data_hub.db`.
- Property checks from `part03_priors_scheduling.md` remain separate: counters never negative, reset boundaries exact, and `429` sets a retry time.

## Decision for Ops

1. Implement five small modules in `data_hub/ingest/` behind the existing CLI names; share only a small typed fetch/snapshot helper, not a generic web scraper.
2. Use the eight feeds in section 2.3 as the active news set; do not add Anthropic RSS or LMArena live parsing until an official, fetchable source is verified.
3. Treat limits and price as human-reviewed seeds: store hashes and diffs, alert humans, and never auto-convert changed legal/prose text into numeric values.
4. Write both normalized rows (`model_catalog`, `quota_limits`, `benchmarks`) and linked provenance `datums`, because PART_03 and the schema require both query paths.
5. Normalise benchmark scores with explicit bounds and store raw values, method, task count, source, and date; missing scores are absent/`UNKNOWN`, never `0`.
6. Keep all fetcher defaults conservative: disabled scheduler, one request per 5 seconds per domain, burst 2, max 2 concurrent workers, conditional GET, 24-hour robots cache, bounded jittered retries, and no key material in logs or exports.

## Open questions / risks

- No verified Anthropic RSS feed URL was found; Anthropic news needs manual curation or a future official feed.
- LMArena blocks automated fetch and LiveCodeBench HTML is dynamic; both need curated files/datasets for values.
- Legal/ToS text changes must be reviewed by a human; auto-parsing is not acceptable.
- Provider limit pages change often; every stale value must remain visible with `verified_on` and confidence rather than being silently refreshed.
