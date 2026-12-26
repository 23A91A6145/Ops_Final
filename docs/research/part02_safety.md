# Part 2 production-safety research

Date: 2026-11-30.

## Secrets

- `keyring.get_password`, `set_password`, `delete_password` use OS stores such as Keychain, Credential Locker, and Secret Service; missing secrets return `None`. Source: `https://keyring.readthedocs.io/en/stable/`
- Headless fallback should be encrypted, not plaintext. `keyrings.cryptfile` uses Argon2id and authenticated AES-GCM. Source: `https://github.com/frispete/keyrings.cryptfile/`
- OWASP says access tokens, passwords, keys, and connection strings must be masked or removed before logging; sanitise CR/LF. Source: `https://cheatsheetseries.owasp.org/cheatsheets/Logging_Cheat_Sheet.html`

## HTTP

- HTTPX default inactivity timeout is 5s; use explicit connect/read/write/pool timeouts. Source: `https://www.python-httpx.org/advanced/timeouts/`
- Use long-lived clients for pooling. Defaults are 20 keepalive and 100 max connections. Source: `https://www.python-httpx.org/advanced/clients/`
- HTTPX transport retries cover connect failures only; application retries are needed for 429/503. Source: `https://www.python-httpx.org/advanced/transports/`
- Rate-limit headers are untrusted input; parse with bounds and never log auth headers. Source: `https://www.python-httpx.org/quickstart/`

## Local service defaults

- Bind to loopback by default; avoid `0.0.0.0` without auth/TLS. Source: `https://uvicorn.dev/settings/`
- Apply request body limits. Source: `https://fastapi.tiangolo.com/advanced/request-body-limits/`

## Testing

- Use `httpx.AsyncClient(transport=ASGITransport(app=app))` for async FastAPI tests; lifespan is not run by ASGITransport. Source: `https://fastapi.tiangolo.com/advanced/async-tests/`
- Streaming responses are tested with `client.stream(...)` and `aiter_lines()`. Source: `https://www.python-httpx.org/quickstart/`

## 429

- `Retry-After` can be seconds or HTTP-date; treat it as minimum wait. Source: `https://www.rfc-editor.org/rfc/rfc9110.html#section-10.2.3`
- 429 responses should not be cached; inspect error type because billing/quota errors need user action. Source: `https://developers.openai.com/api/docs/guides/error-codes`

## Ops decision

Use encrypted-file fallback, structured logs with allowlisted fields, bounded httpx timeouts, in-memory transport in tests, and one bounded fallback before stream start.
