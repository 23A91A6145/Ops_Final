# Provider onboarding

Step-by-step instructions for every provider Ops supports. Do one at a time. After each, run
`ops models refresh`, `ops models list --provider <name>`, and `ops smoke --provider <name>`.

Never paste a key into `ops.yaml`, chat, issues, screenshots, or commits. Keep `free_only` on
until you trust the setup.

## Before you start

```bash
cp ops.yaml.example ops.yaml
cp limits.yaml.example limits.yaml
cp provider_training.yaml.example provider_training.yaml
ops keys list
```

The provider block lives under `providers:` in `ops.yaml`. The `api_key_env` field holds the
**name** of the environment variable, not the key value.

---

## Ollama (local, private)

- **Get it:** https://ollama.com/download
- **Key:** none (optional `OLLAMA_API_KEY`)
- **Base URL:** `http://127.0.0.1:11434/v1`
- **Privacy:** prompts stay on your machine.

```bash
ollama serve
ollama pull qwen2.5-coder:7b     # example; pick one that fits your RAM [verify]
```

```yaml
providers:
  ollama:
    enabled: true
    kind: openai
    base_url: http://127.0.0.1:11434/v1
    api_key_env: OLLAMA_API_KEY
    models: []
    free: true
    tools: true
```

```bash
ops models refresh
ops smoke --provider ollama
```

If tools fail, pick a model that supports tool calling. This is the right provider for private
repositories and the `private` virtual model.

---

## OpenCode Zen

- **Get it:** https://opencode.ai/auth
- **Key:** `OPENCODE_API_KEY`
- **Base URL:** `https://opencode.ai/inference/openai/v1`
- **Caveat:** free models may require the OpenCode client; raw relay support is `UNKNOWN`.
  This provider is marked `feedback_possible`, so private routing skips it.

```bash
export OPENCODE_API_KEY='...'
ops keys set zen --from-env OPENCODE_API_KEY
```

```yaml
providers:
  zen:
    enabled: true
    kind: openai
    base_url: https://opencode.ai/inference/openai/v1
    api_key_env: OPENCODE_API_KEY
    models: []
    free: false
    tools: true
    feedback_possible: true
    source_url: https://opencode.ai/docs/console/api/inference
```

```bash
ops models refresh
ops smoke --provider zen
```

The default config marks Zen `free: false` because free models may require the OpenCode client.
Keep it paid-gated until you verify a model works through the raw API, then update `free` and
`limits.yaml` with a source. If a "free" model needs OpenCode itself, do not route Ops traffic to
it; record the limitation in `docs/LIMITATIONS.md`.

---

## Groq

- **Get it:** https://console.groq.com/keys
- **Key:** `GROQ_API_KEY`
- **Base URL:** `https://api.groq.com/openai/v1`
- **Limits:** https://console.groq.com/docs/rate-limits `[verify]`

```bash
export GROQ_API_KEY='...'
ops keys set groq --from-env GROQ_API_KEY
```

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
    source_url: https://console.groq.com/docs/rate-limits
```

```bash
ops models refresh
ops smoke --provider groq
```

Read the rate-limit page and record `rpm`/`rpd`/`tpm`/`tpd` and the reset rule in `limits.yaml`.

---

## Google Gemini

- **Get it:** https://aistudio.google.com/app/apikey
- **Key:** `GEMINI_API_KEY`
- **Base URL:** `https://generativelanguage.googleapis.com/v1beta/openai`
- **Limits:** Google AI Studio pricing/limits page `[verify]`

```bash
export GEMINI_API_KEY='...'
ops keys set gemini --from-env GEMINI_API_KEY
```

```yaml
providers:
  gemini:
    enabled: true
    kind: openai
    base_url: https://generativelanguage.googleapis.com/v1beta/openai
    api_key_env: GEMINI_API_KEY
    models: []
    free: true
    tools: true
    source_url: https://ai.google.dev/gemini-api/docs/rate-limits
```

```bash
ops models refresh
ops smoke --provider gemini
```

Free-tier limits are often per project, per model, and reset at midnight Pacific. Record the exact
rule you observe.

---

## OpenRouter

- **Get it:** https://openrouter.ai/keys
- **Key:** `OPENROUTER_API_KEY`
- **Base URL:** `https://openrouter.ai/api/v1`
- **Caveat:** free-tier access may require a small lifetime credit purchase; failed attempts can
  count against limits `[verify]`.

```bash
export OPENROUTER_API_KEY='...'
ops keys set openrouter --from-env OPENROUTER_API_KEY
```

```yaml
providers:
  openrouter:
    enabled: true
    kind: openai
    base_url: https://openrouter.ai/api/v1
    api_key_env: OPENROUTER_API_KEY
    models: []
    free: true
    tools: true
    source_url: https://openrouter.ai/docs/api-reference/limits
```

```bash
ops models refresh
ops smoke --provider openrouter
```

Keep paid models disabled at first; free-only routing will avoid them.

---

## NVIDIA NIM

- **Get it:** https://build.nvidia.com/
- **Key:** `NVIDIA_API_KEY`
- **Default base URL:** `http://localhost:8000/v1` (a locally hosted NIM)
- **Hosted alternative:** set `base_url` to the hosted OpenAI-compatible endpoint shown on
  build.nvidia.com `[verify]`.
- **Limits:** https://docs.nvidia.com/nim/ `[verify]`

```bash
export NVIDIA_API_KEY='...'
ops keys set nvidia --from-env NVIDIA_API_KEY
```

```yaml
providers:
  nvidia:
    enabled: true
    kind: openai
    base_url: http://localhost:8000/v1
    api_key_env: NVIDIA_API_KEY
    models: []
    free: true
    tools: true
    source_url: https://build.nvidia.com/
```

```bash
ops models refresh
ops smoke --provider nvidia
```

The default expects a local NIM container. If you use the hosted service, change `base_url` and
re-run the smoke test.

---

## Hugging Face

- **Get it:** https://huggingface.co/settings/tokens
- **Key:** `HF_TOKEN`
- **Base URL:** `https://router.huggingface.co/v1`
- **Caveat:** inference-provider free credits change; reconfirm before enabling `[verify]`.

```bash
export HF_TOKEN='...'
ops keys set huggingface --from-env HF_TOKEN
```

```yaml
providers:
  huggingface:
    enabled: true
    kind: openai
    base_url: https://router.huggingface.co/v1
    api_key_env: HF_TOKEN
    models: []
    free: true
    tools: true
    source_url: https://huggingface.co/docs/inference-providers
```

```bash
ops models refresh
ops smoke --provider huggingface
```

---

## Cerebras

- **Get it:** https://cloud.cerebras.ai/
- **Key:** `CEREBRAS_API_KEY`
- **Base URL:** `https://api.cerebras.ai/v1`
- **Caveat:** public limits are partially `UNKNOWN`; record what you observe `[verify]`.

```bash
export CEREBRAS_API_KEY='...'
ops keys set cerebras --from-env CEREBRAS_API_KEY
```

```yaml
providers:
  cerebras:
    enabled: true
    kind: openai
    base_url: https://api.cerebras.ai/v1
    api_key_env: CEREBRAS_API_KEY
    models: []
    free: true
    tools: true
    source_url: https://cloud.cerebras.ai/
```

```bash
ops models refresh
ops smoke --provider cerebras
```

---

## Mock (no network)

Use the mock provider for tests and demos without any account.

```bash
ops start --config ops.yaml
ops smoke --provider mock
ops agent demo --mock
```

Always run the mock demo before a live demo so you know the product path works even if a provider
is down.

---

## After adding any provider

```bash
ops models list
ops quota
ops hub stale
ops doctor
```

Update `limits.yaml` with a `source_url` and `verified_on` for every number you set. A value with
no source stays `UNKNOWN`.
