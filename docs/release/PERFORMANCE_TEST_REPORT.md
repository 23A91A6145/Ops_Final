# Performance / Concurrency Test Report

Date: 2026-12-19 (local)  
Scope: bounded local verification of in-process API concurrency and rate-limit behavior.

## Environment

- Mode: in-process `httpx.ASGITransport` (no network socket)
- Python: 3.14.4 (`.venv`)
- App: FastAPI `create_app(GatewayState(default_config(mock=True)))`
- DB: temp SQLite files
- Auth: signup session + CSRF headers
- Rate limiter: new in-process fixed-window middleware (`src/ops/gateway/rate_limit.py`, configured via `AppConfig.rate_limit`)
- Command: `.venv/bin/python scripts/load_concurrency_check.py`
- Raw output: `build/load/report.json`

## Cases executed

| Case | Total | Concurrency | RPS | p50 ms | p95 ms | p99 ms | 2xx/200 | 429 | 5xx/transport |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| auth_session_read | 100 | 20 | 2050.75 | 0.87 | 3.46 | 12.89 | 100 | 0 | 0 |
| workflow_list_read | 100 | 20 | 1015.30 | 17.20 | 19.12 | 30.31 | 100 | 0 | 0 |
| memory_list_read | 100 | 20 | 244.86 | 74.33 | 164.73 | 174.84 | 100 | 0 | 0 |
| workflow_create_write | 40 | 10 | 139.07 | 60.30 | 118.60 | 135.18 | 40 | 0 | 0 |
| workflow_write_rate_limit_enforced | 12 | 1 | 429.30 | 0.80 | 4.67 | 4.78 | 5 | 7 | 0 |

## Observations

- No 5xx/transport failures observed in these bounded in-process scenarios.
- Rate-limit middleware returned HTTP 429 with `Retry-After`/`X-RateLimit-*` headers when workflow-write limit was set to 5/min (observed 5 allowed, 7 blocked).
- Concurrent workflow creates (10 concurrent, 40 total) completed without 5xx; functional concurrency correctness is also covered by `tests/unit/test_p13_security_regressions.py` and `tests/unit/test_p12_workflows.py`.

## Limitations (blocking for production-performance signoff)

- Not a real network or multi-process load test; no uvicorn/gunicorn socket load.
- No CPU/memory/DB-connection sampling.
- No external load tool (k6/locust/hey) run.
- Single-process only; in-process fixed-window limiter is **not distributed** and not safe as sole protection behind multiple app instances.
- No PostgreSQL, no real provider network calls, no background queue pressure test.
- No sustained soak/endurance run; no explicit SLO/SLA budget agreed.

## Status

**PARTIAL / NOT RELEASE-SIGNOFF**. Provides reproducible local concurrency + rate-limit evidence only.
