# Part 2 provider research

Date: 2026-11-30. Unknown means not established from primary docs.

| Provider | Base / chat | Models | Auth | Notes | Source |
|---|---|---|---|---|---|
| Ollama | `http://127.0.0.1:11434/v1`, `/chat/completions` | `/v1/models`, `/api/tags` | Local SDKs need any non-empty api key; cloud uses Bearer | OpenAI-compatible tools/streaming; `tool_choice` unsupported; local model may be absent | `https://docs.ollama.com/api/openai-compatibility.md` |
| OpenCode Zen | `https://opencode.ai/inference/openai/v1`, `/chat/completions` | `https://opencode.ai/inference/v1/models` | Bearer `oc_sk_...` or x-api-key | Free-tier chat models only inside OpenCode; external use returns 403 | `https://opencode.ai/docs/console/api/inference` |
| Groq | `https://api.groq.com/openai/v1`, `/chat/completions` | `/models` | Bearer `GROQ_API_KEY` | Tools, SSE; headers `x-ratelimit-*`, `retry-after`; cached tokens excluded | `https://console.groq.com/docs/rate-limits` |
| Gemini | `https://generativelanguage.googleapis.com/v1beta/openai`, `/chat/completions` | native `/v1beta/models` | `x-goog-api-key` or OpenAI api key | Function calling; RPD per project resets midnight Pacific; response headers unknown | `https://ai.google.dev/gemini-api/docs/rate-limits` |
| OpenRouter | `https://openrouter.ai/api/v1`, `/chat/completions` | `/models`, `/key` | Bearer `OPENROUTER_API_KEY` | Free models 20 RPM/50 RPD under 10 credits; 1000 RPD at >=10 credits; `X-RateLimit-*` | `https://openrouter.ai/docs/api_reference/limits.md` |
| NVIDIA NIM | local `http://localhost:8000/v1` or hosted NIM | `/v1/models` | OpenAI endpoints show no request auth | Tools/streaming depend on engine; rate headers unknown | `https://docs.nvidia.com/nim/large-language-models/reference/api-reference.md` |
| Hugging Face | `https://router.huggingface.co/v1`, `/chat/completions` | `/v1/models` | Bearer `HF_TOKEN` | Tools and SSE; routes `:fastest`, `:cheapest`, provider suffix | `https://huggingface.co/docs/inference-providers/guides/function-calling.md` |
| Cerebras | `https://api.cerebras.ai/v1`, `/chat/completions` | `/v1/models` | Bearer `CEREBRAS_API_KEY` | Tools and SSE; dual TPM buckets; headers unknown | `https://inference-docs.cerebras.ai/support/rate-limits` |

## Ops adapter decision

Use one OpenAI-compatible adapter with per-provider base URL, auth header, model-list strategy, and header parser. Gemini uses an OpenAI-compatible chat endpoint but native model listing. Zen stays disabled for free-tier raw relay; paid Console models can be enabled with a key.
