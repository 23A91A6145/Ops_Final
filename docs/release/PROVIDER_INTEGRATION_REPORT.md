# Provider Integration Report

Date: 2026-12-19  
Status: **BLOCKED (live credentials) / PARTIAL (mock/local code)**

## Code-verified

- Provider registry/adapters/config exist (`src/ops/providers/*`, `src/ops/config.py`).
- Mock provider available for deterministic local tests/e2e.
- Secret lookup supports env/keyring/encrypted store (`src/ops/secrets/store.py`); provider errors redact key-like patterns.
- Base URL validation rejects invalid/unsafe URL forms (`src/ops/providers/urls.py`).
- Router lab comparisons record measured metadata and prompt hash/char count; prompt text not stored (`src/ops/router/lab.py`).

## Local verification

- Unit/integration tests using mock providers passed as part of `pytest -q` (376 passed).
- E2E smoke used local mock provider only.

## Not verified / blocked

- Live provider authentication/connectivity/model availability (OpenAI-compatible/Ollama/Groq/Gemini/etc.) — no real credentials available in this session.
- Real rate-limit/retry/fallback behavior against live provider responses.
- Real cost/usage accounting against provider billing.
- Provider-backed embedding quality (deterministic local hash embeddings only).

## Required action

Run operator-approved live smoke with real credentials in a controlled env:

```bash
# example shape; set provider-specific env vars outside shell history/logs
.venv/bin/ops smoke --config <config-with-enabled-provider>
```

Capture redacted outputs (no keys/prompts/secrets) and update this report.
