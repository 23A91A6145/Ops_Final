# PART_03 quota-engine research

Verified 2026-11-30. Provider limits change often; treat every number as a sourced seed, not live truth. This note is for `src/ops/quota/` and `data_hub/schema.sql`; it does not change code.

## Authoritative facts

### HTTP retry semantics

- RFC 9110 defines `Retry-After` as the time a user agent ought to wait before a follow-up request. Its value is either an HTTP-date or `delay-seconds`; a delay is a non-negative decimal integer in seconds: https://www.rfc-editor.org/rfc/rfc9110.html#section-10.2.3
- HTTP recipients MUST accept all three HTTP-date formats; HTTP-date is always UTC. A clock should be synchronised to UTC (e.g. NTP): https://www.rfc-editor.org/rfc/rfc9110.html#section-5.6.7
- `429 Too Many Requests` means too many requests in a given time; responses SHOULD explain the condition and MAY include `Retry-After`. The RFC does not define how servers identify users or count requests: https://www.rfc-editor.org/rfc/rfc6585.html#section-4
- Python `email.utils.parsedate_to_datetime()` parses the familiar date forms, returns an aware datetime when an offset/GMT is present, and can return a naive datetime for `-0000`/asctime-style input; RFC 9110 says such HTTP dates are UTC, so treat naive parsed HTTP dates as UTC: https://docs.python.org/3/library/email.utils.html#email.utils.parsedate_to_datetime

### Provider behaviour worth modelling

- OpenAI: RPM/RPD/TPM/TPD limits are hit by whichever is reached first; limits are organization/project-level, not user-level. Headers include `Retry-After`, `x-ratelimit-limit-*`, `x-ratelimit-remaining-*`, and `x-ratelimit-reset-*` durations. `Retry-After` on temporary `429`/`503` is a minimum wait; it does not make quota/billing errors retryable. If a valid delay exceeds the configured maximum, defer rather than retry sooner; failed attempts still count toward limits: https://developers.openai.com/api/docs/guides/rate-limits
- Anthropic: limits are RPM, input TPM and output TPM; the API explicitly uses a token bucket, continuously replenished up to the maximum rather than reset at fixed intervals. `retry-after` is seconds; `anthropic-ratelimit-*-reset` headers are RFC 3339 instants. Spend-cap `429` has no `retry-after` and retrying cannot help: https://platform.claude.com/docs/en/api/rate-limits
- Gemini: RPM, input TPM and RPD are checked independently; exceeding any triggers an error. Limits are per project, not per API key; RPD quotas reset at midnight Pacific time. Spend-based limits use a rolling 10-minute window and do not apply to the Free tier: https://ai.google.dev/gemini-api/docs/rate-limits
- Groq: RPM/RPD/TPM/TPD/ITPM/OTPM exist; cached tokens do not count; limits are organization-level. Crucially, `x-ratelimit-limit-requests`/`remaining-requests`/`reset-requests` always refer to RPD, while the token headers refer to TPM; `retry-after` is only set on `429`, other headers are always included: https://console.groq.com/docs/rate-limits
- OpenRouter: free `:free` models are 20 RPM / 50 RPD below 10 lifetime credits, or 20 RPM / 1000 RPD at/above the threshold. Extra keys/accounts do not raise limits. `GET /api/v1/key` exposes `free_model_daily_requests` for the current UTC day and an `expires_at` field. Successful inference responses do not include `X-RateLimit-*` headers; a `429` may include `Retry-After`: https://openrouter.ai/docs/api/reference/limits
- Trial/credit expiry is account state, not a rate bucket. OpenRouter exposes key `expires_at` (URL above); OpenAI says prepaid/promotional credits expire after one year unless stated otherwise: https://help.openai.com/en/articles/8264644-setting-up-and-managing-prepaid-api-billing ; Google Cloud free-trial credits are excluded from Gemini API usage from March 2026: https://aistudio.google.com/docs/billing

### Clocks and reset rules

- `time.monotonic()` cannot go backwards and is unaffected by system clock updates, but its reference point is undefined so only differences are valid. `time.time()` can go backwards if the system clock is set back: https://docs.python.org/3/library/time.html#time.monotonic and https://docs.python.org/3/library/time.html#time.time
- Use aware UTC datetimes: Python prefers `datetime.now(UTC)` over naive `utcnow()`: https://docs.python.org/3/library/datetime.html#datetime.datetime.now and https://docs.python.org/3/library/datetime.html#datetime.UTC
- Use `zoneinfo.ZoneInfo` for IANA time zones such as `America/Los_Angeles`; it handles DST offsets and the `fold` disambiguation: https://docs.python.org/3/library/zoneinfo.html
- Reset semantics are provider-specific: `utc_midnight` is a calendar-day key in UTC (OpenRouter free daily); a provider with midnight Pacific needs a `custom` calendar-day rule with `reset_timezone=America/Los_Angeles` (Gemini); `rolling_24h` is a sliding sum of events newer than `now - 24h`; `rolling_minute` is a token bucket with capacity `limit` and refill `limit / 60s`, matching Anthropic's documented continuous replenishment. Do not treat a 60-second window starting at the first request as equivalent to any of these.

### Persistence and concurrency

- SQLite serialises writes: multiple readers are possible, but only one write transaction at a time; `BEGIN IMMEDIATE` starts a write immediately and may fail with `SQLITE_BUSY`: https://www.sqlite.org/lang_transaction.html
- SQLite transactions are serializable; WAL lets readers and writers proceed concurrently but still allows one writer, requires a local filesystem, and auto-checkpoints around 1000 pages: https://sqlite.org/isolation.html and https://www.sqlite.org/wal.html
- A WAL-reset corruption bug affects SQLite 3.7.0 through 3.51.2; fix versions include 3.51.3 and backports 3.44.6/3.50.7. The local interpreter at verification reported SQLite 3.46.1: https://www.sqlite.org/wal.html#wal_reset_bug
- Python `sqlite3.connect()` defaults to `timeout=5.0`, `isolation_level='DEFERRED'`, and `check_same_thread=True`; `sqlite3.threadsafety` depends on the compiled library, so do not share a connection across threads by default: https://docs.python.org/3/library/sqlite3.html
- `asyncio.Semaphore`/`BoundedSemaphore` counters never go below zero; asyncio primitives are not thread-safe and have no `timeout` argument, so use `asyncio.wait_for()` for bounded admission waits: https://docs.python.org/3/library/asyncio-sync.html#asyncio.Semaphore
- Ubuntu Desktop 26.04 LTS guidance is 6 GB RAM and 25 GB storage for a comfortable experience; 16 GB RAM / 512 GB SSD is comfortably above that. Ubuntu swap guidance for 16 GB suggests about 4 GB without hibernation and about 20 GB with hibernation, with swappiness 10 recommended for desktop use: https://documentation.ubuntu.com/release-notes/26.04/#requirements-and-compatibility and https://help.ubuntu.com/community/SwapFaq/

## Repo fit

- `src/ops/quota/tracker.py` currently uses `time.time`, a 60-second window anchored at first use, UTC-midnight daily counters, in-memory state, and no TPM/TDP, expiry, concurrency, persistence or `retry_at` return.
- `src/ops/quota/headers.py` parses `Retry-After` and `x-ratelimit-*`, but is not clock-injectable and does not encode Groq's RPD/TPM header mapping or Anthropic RFC 3339 resets.
- `src/ops/quota/limits.py` has `window`/`reset_timezone` but no `reset_rule`, `concurrency` or `expires_at`.
- `data_hub/schema.sql` has `quota_limits` but no usage/state table, despite PART_03 requiring persistence. `ops plan/PART_03.md` also requires stale-limit warnings when `verified_on` is older than 14 days.

## Decision for Ops

1. Add an injectable `Clock` protocol with `wall_utc() -> datetime` and `monotonic() -> float`; tests replace both. Use monotonic time only for in-process bucket refill, and wall UTC for HTTP dates, reset boundaries, expiry and persisted retry times. On restart, load persisted wall timestamps, clamp elapsed time to `>= 0`, and cap refill at bucket capacity.
2. Replace `UsageState` with durable `quota_state` + `quota_events` rows in the existing SQLite DB. Keep values in `INTEGER`s with `CHECK (>= 0)` plus Python clamping. `remaining = max(0, limit - used)`; header updates use `used = clamp(max(local_used, limit - header_remaining), 0, limit)`, so provider headers can reduce but never grant or negative local quota. Reset boundaries set counters to zero; never subtract across a boundary.
3. Implement `reset_rule` exactly: `utc_midnight` uses `wall_utc().date()`; `custom` uses `ZoneInfo(reset_timezone)` and local midnight; `rolling_24h` sums/prunes event rows newer than `now - 24h`; `rolling_minute` uses RPM and TPM token buckets refilling at `limit / 60s`. Header `reset` values override the local estimate when present; `Retry-After` sets a wall-clock `blocked_until`, not a counter decrement.
4. `can_serve(model, est_tokens) -> (ok, reason, retry_at)` should check, in order: trial/key expiry (hard stop, no retry time), `Retry-After` block, concurrency, request bucket, token bucket, then daily quota. `retry_at` is the block end, next reset, or token-refill time when computable. Retry billing/quota errors are permanent for routing purposes; honor `Retry-After` only for transient rate limits/overload.
5. Keep concurrency limits in `limits.yaml`/`quota_limits`; use per-scope `asyncio.BoundedSemaphore` in the FastAPI process for admission, default `1` when unknown, acquire with `asyncio.wait_for` or `locked()` so the router can switch models, and always release in `finally`. For multi-process safety, add expiring DB leases with `BEGIN IMMEDIATE` rather than trusting in-memory semaphores alone.
6. Persist counters, day keys, bucket tokens, last refill wall time, `blocked_until`, `expires_at`, and recent events. Use short `BEGIN IMMEDIATE` read-modify-write transactions and a busy timeout; avoid WAL until SQLite is at least 3.51.3 (or a fixed backport), since the current system is older.
7. Safe defaults: enable free/local providers only; unknown numeric limits are `UNKNOWN`, not zero or unlimited; OpenRouter free starts at 20 RPM / 50 RPD; Gemini daily uses Pacific midnight; Groq request headers are RPD; no key/account rotation; warn (do not auto-trust) when `verified_on` is older than 14 days and require `source_url` + confidence for every limit.
