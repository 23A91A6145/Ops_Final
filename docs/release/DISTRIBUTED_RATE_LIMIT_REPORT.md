# Distributed Rate Limit Report

Date: 2026-12-19  
Status: **PASS (local real-Redis multi-instance proof) / PARTIAL (production deployment unverified)**

## Scope
Inbound API rate limiting in `src/ops/gateway/app.py` + `src/ops/gateway/rate_limit.py`.

## Implementation
- Backend abstraction: `MemoryRateLimiter` (single-process fallback) and `RedisRateLimiter` (atomic fixed-window `INCR` + `EXPIRE`).
- Config (`src/ops/config.py`): `rate_limit.backend=memory|redis`, `redis_url`, `redis_prefix`, `fail_open`, limits/windows.
- Middleware: bucketed limits for auth/workflow/memory/provider/workspace/api; key uses authenticated user when available (`user:<id>:ip:<ip>`) else IP; 429 with `Retry-After`; backend error returns 503 unless `fail_open=true`.
- Safety fixes (this session): `/v1/chat/completions` requires local session when `auth.enabled && auth.require_session_for_chat && users exist` (configurable; default true). Request body limit enforces chunked bodies too.

## Verification (executed)

| Check | Command | Result |
|---|---|---|
| Unit tests (memory + simulated shared backend) | `.venv/bin/pytest -o addopts="" -q tests/unit/test_rate_limit.py` | PASS (9 tests) |
| Real Redis shared-backend test | `OPS_TEST_REDIS_URL=redis://127.0.0.1:16379/0 .venv/bin/pytest -o addopts="" -q tests/unit/test_rate_limit_redis.py` | PASS (1 test) |
| Real Redis multi-instance proof (2 uvicorn processes, shared Redis) | `OPS_TEST_REDIS_URL=redis://127.0.0.1:16379/0 .venv/bin/python scripts/rate_limit_multi_instance_check.py` | PASS (`ok:true`, ports 18787/18788, counts `200:4, 429:8`) |
| Bounded in-process load | `.venv/bin/python scripts/load_concurrency_check.py` | PASS (429 observed, no 5xx; prior report `build/load/report.json`) |

Latest multi-instance sample: 12 requests in 0.0462s (`259.85 req/s`), process CPU `64.96%` / `43.31%`, RSS `94.31 MiB` / `95.23 MiB`. CI now runs the Redis backend unit proof, multi-instance proof, and Playwright smoke in `.github/workflows/ci.yml`.

Evidence artifact: `build/load/rate_limit_multi_instance.json`.

## Limits / not verified
- Not a real production deployment proof (no TLS/LB/proxy/WAF, no multi-host, no long soak).
- Redis availability/HA/monitoring not configured.
- `fail_open=true` is unsafe for abuse prevention; default is false.
- In-process memory backend remains non-distributed by design.

## Rollback
Set `rate_limit.backend: memory` (default) and restart. No data migration.
