# Provider adapters and capability contract

## 1. Current implementation

`src/ops/providers/base.py` defines the `Provider` protocol and typed models; `openai_compatible.py`
implements it; `mock.py` provides deterministic offline use; `capabilities.py` defines explicit
capability flags and request checks; `registry.py` builds adapters from `ops.yaml`; `urls.py`
centralizes SSRF-safe URL validation.

```python
class Provider(Protocol):
    def provider_id(self) -> str: ...
    async def chat(self, request: ChatRequest, model: str) -> ChatResponse: ...
    def stream(self, request: ChatRequest, model: str) -> AsyncGenerator[ChatChunk, None]: ...
    async def list_models(self) -> list[ModelInfo]: ...
    def capabilities(self) -> list[ModelInfo]: ...
    def capability_flags(self, model: ModelInfo | None = None) -> dict[str, bool]: ...
    def health(self) -> dict[str, Any]: ...
```

Configured providers (all `kind: openai`): ollama, openrouter, groq, gemini, nvidia,
huggingface, cerebras, zen. `free_only: true`, `daily_paid_cap_usd: 0.0`,
`require_paid_consent: true` by default.

## 2. Capability matrix (implemented locally)

| Capability key | Meaning | Declaration source |
|---|---|---|
| `chat` | Non-streaming completion | Adapter-kind contract |
| `stream` | Incremental chunks | `stream` config flag |
| `tools` | Tool/function calling | `tools` provider flag ∩ per-model flag |
| `json` | Structured output (`response_format`) | `structured_output` config flag |
| `vision` | Image input | `vision` config flag |
| `embeddings` | Vector output | `embeddings` config flag (adapter method not implemented) |
| `long_context` | Declared context window | `context_window` provider/model metadata |
| `reasoning` | Extended reasoning controls | `reasoning` config flag |
| `model_discovery` | `/models` discovery | Adapter `list_models` implementation |
| `health` | Health status surface | Adapter `health` implementation |

The flags are exposed on `/v1/models`, `/api/v1/models`, `/api/v1/providers`, Studio provider
rows/check responses, and provider `health()`. Mock models intersect provider flags with each
model's `tools`/`context_window`. Unsupported requests raise
`ProviderError(kind="unsupported_capability")` with status `400` and a clear public message
before any network call; there is **no** silent degradation or fallback to a different capability.
Live provider discovery is a separate, explicit Studio `probe` action; it performs a model-list
request only, never a chat completion, and records `live: true`/`checked: "live"`.

## 3. Adapter flow

```mermaid
sequenceDiagram
  participant R as Router
  participant G as Gate/Quota
  participant A as Adapter
  participant P as Provider API
  participant S as Redactor
  R->>G: preflight(provider, model, privacy, cost)
  G-->>R: allow | refuse(reason)
  R->>A: chat(request, model)
  A->>S: redact secrets/private paths
  S-->>A: safe payload
  A->>P: HTTPS request (timeout, bounded)
  P-->>A: response | error(headers)
  A->>A: parse + validate schema
  A-->>R: ChatResponse | ProviderError
  A->>G: record usage
```

## 4. Error model

`ErrorKind`: `rate_limit`, `quota_exhausted`, `server`, `timeout`, `auth`, `invalid`,
`unsupported_capability`, `unknown`. `ProviderError` carries `status_code`, `provider`, `model`,
`retry_after`, and safe `headers`.

Mapping rules:
- `429` → `rate_limit` (capture `retry-after`).
- Quota/credit exhaustion → `quota_exhausted`.
- `401/403` → `auth` (never echo the key).
- `5xx` → `server`; network/timeout → `timeout`; malformed JSON response → `server`.
- Malformed/unsupported request → `invalid`; undeclared capability → `unsupported_capability`.
- Public messages are sanitized; the provider's own key and common token/Bearer forms are
  redacted from upstream error text, and raw provider bodies stay server-side.

## 5. Security and limits

- Only `providers` (plus `catalog`, `data_hub`, `index/embed.py`) perform outbound model HTTP.
- HTTPS only (except loopback Ollama); URLs built by `urls.py`; no arbitrary user URLs.
- Timeouts, max response size, and concurrency caps; no unbounded retries.
- Keys from keyring/encrypted store; never returned, logged, or sent to another provider.
- Private/confidential content never routed to feedback/training-enabled providers (gate).

## 6. Health and testing

- `health()` returns status without leaking credentials. Network adapters report
  `status: "configured"` and `live: false`; mock reports `status: "ok"` and `live: true`.
- Studio `.../test` is config-only (`checked: "configuration"`, `live: false`); Studio
  `.../probe` performs an explicit live model-list check and catalog upsert.
- SSRF URL validation runs at config validation (`ProviderConfig`) and again before runtime
  provider settings updates, so blocked URLs cannot partially mutate gateway state.
- Contract tests run every adapter against fixtures/mock transport: success, stream, tool call,
  structured output, each error kind, timeout, malformed JSON, credential redaction, and
  capability rejection (`tests/unit/test_p07_providers.py` plus existing provider tests).
- Live smoke remains opt-in with user-provided credentials and never runs in unit tests.
