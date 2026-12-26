# Provider Support Matrix

- **Date:** 2026-12-22 (re-verified in Phase 11B)
- **Scope:** Provider adapters/configuration actually present in this repository. Configuration presence is not evidence of live quality or availability.

## Implementation summary

| Provider | Config kind | Default enabled | Base URL in config example/default | Adapter path | Local verification | Live verification |
|---|---|---|---|---|---|---|
| `mock` | `mock` | Enabled for `ops start --mock` (default config mock=True) | N/A (deterministic in-process) | `src/ops/providers/mock.py` | **VERIFIED LOCALLY** (unit, gateway, lifecycle, UI tests) | N/A |
| `openai` | `openai` | No | `https://api.openai.com/v1` | `OpenAICompatibleProvider` | Fixture/mock transport | **BLOCKED** (no key supplied) |
| `ollama` | `ollama` | No | `http://127.0.0.1:11434/v1` | `src/ops/providers/ollama.py` | Fixture/mock transport; config has local URL allowance | **BLOCKED / NOT RUN** (no local Ollama service verified) |
| `openrouter` | `openrouter` | No | `https://openrouter.ai/api/v1` | `src/ops/providers/openrouter.py` | Fixture/mock transport; capability/URL tests | **BLOCKED** (no key supplied) |
| `groq` | `groq` | No | `https://api.groq.com/openai/v1` | `src/ops/providers/groq.py` | Fixture/mock transport | **BLOCKED** (no key supplied) |
| `gemini` | `gemini` | No | `https://generativelanguage.googleapis.com` | `src/ops/providers/gemini.py` | Fixture/mock transport; discovery parsing tests | **BLOCKED** (no key supplied) |
| `anthropic` | `anthropic` | No | `https://api.anthropic.com` | `src/ops/providers/anthropic.py` | Fixture/mock transport; chat/model/auth tests | **BLOCKED** (no key supplied) |
| `nvidia` | `openai` | No | `http://localhost:8000/v1` | `OpenAICompatibleProvider` | Fixture/mock transport; loopback URL allowed | **BLOCKED / NOT RUN** |
| `huggingface` | `openai` | No | `https://router.huggingface.co/v1` | `OpenAICompatibleProvider` | Fixture/mock transport | **BLOCKED** (no key supplied) |
| `cerebras` | `openai` | No | `https://api.cerebras.ai/v1` | `OpenAICompatibleProvider` | Fixture/mock transport | **BLOCKED** (no key supplied) |
| `zen` | `openai` | No | `https://opencode.ai/inference/openai/v1` | `OpenAICompatibleProvider` | Fixture/mock transport | **BLOCKED** (no key supplied; not free, `feedback_possible: true`) |

Notes:
- Dedicated native adapters exist for `anthropic`, `gemini`, `openrouter`, `groq`, and `ollama`; all other providers use `OpenAICompatibleProvider` with config-driven auth headers/model discovery.
- Anthropic uses the Messages API (`POST /v1/messages`) with `x-api-key` header.
- Gemini uses the Generative Language API (`POST /v1beta/models/{model}:generateContent`) with API key in the URL query parameter.
- OpenRouter, Groq, and Ollama are OpenAI-compatible and subclass `OpenAICompatibleProvider`.
- Ollama runs locally and does not require an API key.
- Provider keys use key environment vars in config (`OPENROUTER_API_KEY`, `GROQ_API_KEY`, `GEMINI_API_KEY`, `NVIDIA_API_KEY`, `HF_TOKEN`, `CEREBRAS_API_KEY`, `OPENCODE_API_KEY`, `OLLAMA_API_KEY`, `ANTHROPIC_API_KEY`) and local secret storage; keys are never stored in `.ops/auth.db`/repo/logs.
- Studio `.../test` is configuration-only; `.../probe` performs an explicit live model-list call. Neither calls chat completions.
- Live provider/embedding quality and current free-tier limits are **unverified**; `ops doctor` reports 6 stale `limits.yaml` entries (`verified_on` 21 days old).

## Capability contract

| Capability key | Meaning | Source | Enforcement |
|---|---|---|---|
| `chat` | Non-streaming completion | Adapter contract | Required for chat requests |
| `stream` | Incremental chunks | Config `stream` | Request rejected if undeclared |
| `tools` | Tool/function calling | Provider config ∩ per-model flag | Rejected before network call (`ProviderError(unsupported_capability)`) |
| `json` | Structured output (`response_format`) | Config `structured_output` | Rejected if undeclared |
| `vision` | Image input | Config `vision` | Rejected if undeclared |
| `embeddings` | Vector output | Config `embeddings` + embeddings adapter | Mock-tested; live external embeddings unverified |
| `long_context` | Declared context window | Config/model `context_window` | Requests exceeding known window dropped in routing; unknown window conservative |
| `reasoning` | Extended reasoning controls | Config `reasoning` | Rejected if undeclared |
| `model_discovery` | Model listing | Adapter/model discovery | `/models` and explicit probe |
| `health` | Health surface | Adapter `health()` | Reports configured/ok without leaking keys |

Capabilities are intersected with per-model flags where applicable; unsupported capabilities fail closed before any network call. There is no silent fallback to a different capability or provider.

## Error mapping contract (shared OpenAI-compatible adapter)

| Upstream condition | `ErrorKind` | Public handling |
|---|---|---|
| HTTP 429 | `rate_limit` | Surface safe retry-after; quota tracker/resilience can react |
| Quota/credit exhaustion | `quota_exhausted` | Mark provider unavailable/cool down |
| HTTP 401/403 | `auth` | Sanitized message; key never echoed |
| HTTP 5xx / malformed JSON | `server` | Sanitized server error |
| Timeout/network failure | `timeout` | Bounded retry/backoff per resilience config |
| Invalid/unsupported request | `invalid` / `unsupported_capability` | Reject before or at adapter with clear message |
| Unknown | `unknown` | Sanitized error |

## Verification and gaps

- Local evidence: provider/config/capability tests under `tests/unit/` (including `test_p07_providers.py`, `test_provider_adapters.py`), lifecycle acceptance with a local OpenAI-compatible stub provider (`25/25`), web mock flows.
- **Blocked:** real-provider chat/tool/vision/embedding smoke, provider quota accuracy, live model discovery, and paid-call behavior all require user-supplied credentials and explicit authorization. Synthetic benchmarks do not establish provider superiority.
- **Not supported:** native provider-specific SDK features, automatic credential provisioning, RBAC per provider, and guaranteed free-tier limits.
