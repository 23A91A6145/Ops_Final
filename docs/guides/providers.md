# Provider guide

Providers are configured in `ops.yaml`. All network providers are implemented through one OpenAI-compatible adapter with provider-specific base URLs, auth headers, model-list strategies, and error classification.

## Enabled providers

| Provider | Default base URL | Auth | Model list | Notes |
|---|---|---|---|---|
| Ollama | `http://127.0.0.1:11434/v1` | none/local | OpenAI `/models` | Local/private; tool support varies by model. |
| OpenCode Zen/Console | `https://opencode.ai/inference/openai/v1` | `OPENCODE_API_KEY` | OpenAI `/models` | Current Console endpoint; raw free Zen relay remains UNKNOWN. |
| Groq | `https://api.groq.com/openai/v1` | `GROQ_API_KEY` | OpenAI `/models` | Parse rate-limit headers; limits are data. |
| Gemini | `https://generativelanguage.googleapis.com/v1beta/openai` | `x-goog-api-key` | native `/v1beta/models` | OpenAI chat path with native model list. |
| OpenRouter | `https://openrouter.ai/api/v1` | `OPENROUTER_API_KEY` | OpenAI `/models` | Free and paid models must be tagged from source data. |
| NVIDIA NIM | `http://localhost:8000/v1` | `NVIDIA_API_KEY` | OpenAI `/models` | Usually local/self-hosted; verify model list. |
| Hugging Face | `https://router.huggingface.co/v1` | `HF_TOKEN` | OpenAI `/models` | Credits/paid consent remain user inputs. |
| Cerebras | `https://api.cerebras.ai/v1` | `CEREBRAS_API_KEY` | OpenAI `/models` | Rate limits partially UNKNOWN. |

## Add or enable a provider

A provider must exist in `ops.yaml` before Studio can show it. Studio can then enable or disable
it, save or remove its key, and run a configuration check. Studio does **not** create new provider
entries; edit `ops.yaml`, restart the gateway (`ops restart`), then use
`ops smoke --provider <name>` for a real
request. Administrators can also call `POST /v1/ops/studio/providers/{name}/probe` (with CSRF) for
an explicit live model-list probe; it is separate from the configuration check and does not send a
chat completion.

```yaml
providers:
  groq:
    enabled: true
    kind: openai
    base_url: https://api.groq.com/openai/v1
    api_key_env: GROQ_API_KEY
    models: []
    free: true
    tools: true
    stream: true
    structured_output: false
    vision: false
    embeddings: false
    reasoning: false
    source_url: https://console.groq.com/docs/rate-limits
```

Capability flags declare what a provider supports (`chat` is implicit, plus `stream`, `tools`,
`json` via `structured_output`, `vision`, `embeddings`, `reasoning`). Requests requiring an
undeclared capability fail before any network call with `unsupported_capability`. `/v1/models` and
`/api/v1/models` expose effective per-model capability metadata; `/api/v1/providers` reports
provider-level flags and health. `base_url` is validated before use: only HTTP(S), no embedded
credentials, no metadata hosts, and no link-local/reserved/multicast addresses.

Store the secret without printing it:

```bash
ops keys set groq --from-env GROQ_API_KEY
```

Refresh the catalogue:

```bash
ops models refresh
ops models list
ops models list --provider groq
```

Smoke test one provider (this makes a real minimal request):

```bash
ops smoke --provider groq
```

If no model is configured, `ops smoke` asks the provider for its model list first. Pass
`--model <provider/model>` to choose a specific one. In Studio, the **Check** button only validates
local configuration and key presence; it does not spend quota.

## Provenance rule

No rate limit is hardcoded in an adapter. Limits live in `limits.yaml` and must carry `source_url`, `verified_on`, confidence, and whether the value is `UNKNOWN`.

## Feedback and privacy

Models with possible prompt feedback are excluded unless `privacy.allow_feedback_models` is enabled. `auto`, `private`, `cheap`, and `fast` are virtual aliases; `private` requires a local provider such as mock or Ollama.
