# Connect coding agents to Ops

Start the gateway first:

```bash
ops start --mock          # or: ops serve --config ops.yaml
curl -sS http://127.0.0.1:8787/healthz
```

Every client below points at the OpenAI-compatible base URL `http://127.0.0.1:8787/v1` and uses a virtual model: `auto`, `private`, `cheap`, or `fast`. The API key is a non-empty placeholder; Ops does not use it for local access. Provider keys stay in the Ops keyring.

> Compatibility was authored against each client's documented OpenAI-compatible settings. Only the gateway protocol is tested locally; Cline, Continue, and Aider were not installed in this offline session, so their rows are marked "config authored, live run not performed".

## OpenCode

Installed and checked: OpenCode `1.18.3`.

Legacy provider shape (`opencode.jsonc`, also in `opencode.jsonc.example`):

```jsonc
{
  "$schema": "https://opencode.ai/config.json",
  "model": "ops/auto",
  "provider": {
    "ops": {
      "npm": "@ai-sdk/openai-compatible",
      "name": "Ops Gateway",
      "options": { "baseURL": "http://127.0.0.1:8787/v1" },
      "models": {
        "auto": { "name": "Ops Auto" },
        "private": { "name": "Ops Private" },
        "cheap": { "name": "Ops Cheap" },
        "fast": { "name": "Ops Fast" }
      }
    }
  }
}
```

The v2 shape uses `providers` and `settings.baseURL`; see `opencode.v2.jsonc.example`. Select the shape that matches your installed binary.

Caveats:

- Use `ops/auto` in config, or `auto` when a client sends the model id directly.
- Streaming and tool calls are OpenAI-shaped. Retry/fallback happens only before the first streamed chunk.
- Ops does not rotate accounts or share keys. Free limits are respected as configured.
- Account/session endpoints are for Studio; the OpenAI-compatible chat endpoint does not need a local login.

## Cline

In Cline's settings:

1. API Provider: **OpenAI Compatible**.
2. Base URL: `http://127.0.0.1:8787/v1`.
3. API Key: `ops-local` (any non-empty placeholder).
4. Model ID: `auto`.
5. Leave custom headers empty unless you put a token in front of Ops.
6. Disable image/vision assumptions unless the routed model supports them.

Caveats:

- Cline uses tool calls heavily; `mock/mid` and `mock/strong` support tools, while the weak mock model rejects them.
- Very large Cline prompts can hit per-minute provider limits; Ops reports the selected model in `x-ops-model` and the reason in `x-ops-reason`.
- Context length depends on the selected provider model, not on a fixed Ops limit.

## Continue

`~/.continue/config.yaml` (Continue config schema varies by version):

```yaml
name: Ops Local
version: 0.0.1
schema: v1
models:
  - name: Ops Auto
    provider: openai
    model: auto
    apiBase: http://127.0.0.1:8787/v1
    apiKey: ops-local
    roles:
      - chat
      - edit
      - apply
```

Older `config.json` shape:

```json
{
  "models": [
    {
      "title": "Ops Auto",
      "provider": "openai",
      "model": "auto",
      "apiBase": "http://127.0.0.1:8787/v1",
      "apiKey": "ops-local"
    }
  ]
}
```

Caveats:

- Continue may send `/v1/models` at startup; Ops exposes the virtual aliases there.
- Autocomplete/embeddings models are separate; point them at a local Ollama model or leave them unset. Ops is a chat router, not an embeddings server.
- Streaming differences are UNKNOWN until a live Continue session is recorded.

## Aider

```bash
export OPENAI_API_BASE=http://127.0.0.1:8787/v1
export OPENAI_API_KEY=ops-local
aider --model openai/auto
```

Equivalent flags:

```bash
aider --model openai/auto \
  --openai-api-base http://127.0.0.1:8787/v1 \
  --openai-api-key ops-local
```

Caveats:

- Aider does not require tool calling; plain chat completion is enough.
- Use `openai/auto` so Aider treats the model as a generic OpenAI-compatible id. If a version rejects it, use the model listed by `curl -sS http://127.0.0.1:8787/v1/models`.
- Aider may stream; a provider failure after the first chunk is returned as an error chunk and is not retried.
- Very small provider windows can make Aider's repo map too large; lower the map token budget or use `ops/cheap`.

## Compatibility matrix

| Client | Version checked | Transport | Streaming | Tool calls | Status |
|---|---|---|---|---|---|
| OpenCode | 1.18.3 installed | OpenAI `/v1/chat/completions` | yes | yes (model-dependent) | config examples in repo; live task not run |
| Cline | not installed | OpenAI-compatible | yes | yes (model-dependent) | config authored; live run not performed |
| Continue | not installed | OpenAI-compatible | yes | varies by feature | config authored; live run not performed |
| Aider | not installed | OpenAI-compatible | yes | not required | config authored; live run not performed |

## Verification checklist

```bash
curl -sS http://127.0.0.1:8787/v1/models
curl -sS http://127.0.0.1:8787/v1/chat/completions \
  -H 'content-type: application/json' \
  -d '{"model":"auto","messages":[{"role":"user","content":"Say OK."}]}'
curl -sS 'http://127.0.0.1:8787/v1/ops/decisions?limit=1'
```

A real client row should only be marked "verified" after a recorded run that names the client version, model, whether tools were offered, and whether the stream completed. Do not invent that evidence.
