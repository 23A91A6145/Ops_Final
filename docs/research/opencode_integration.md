# OpenCode integration note

## Detected local state

- Installed: `opencode 1.18.3`
- Public docs consulted on 2026-11-30 describe newer OpenCode v2 provider config.
- Ops must detect version before writing a config file.

## Legacy shape for installed 1.18.3

```json
{
  "$schema": "https://opencode.ai/config.json",
  "model": "ops/auto",
  "provider": {
    "ops": {
      "npm": "@ai-sdk/openai-compatible",
      "name": "Ops Gateway",
      "options": {
        "baseURL": "http://127.0.0.1:8787/v1"
      },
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

## V2 shape from current docs

```json
{
  "$schema": "https://opencode.ai/config.json",
  "model": "ops/auto",
  "providers": {
    "ops": {
      "name": "Ops Gateway",
      "settings": {
        "baseURL": "http://127.0.0.1:8787/v1"
      },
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

Current docs allow `env`, `package`, `headers`, `body`, `compatibility`, and `models`; the compatible package named in docs is `@opencode/ai/providers/openai-compatible`.

## Zen constraint

Official Zen docs state free-tier chat models require OpenCode. Ops therefore does not assume that `https://opencode.ai/inference/openai/v1/chat/completions` can be relayed as a normal provider in v0.1. The adapter stays disabled until tested.

## Privacy

Big Pickle and several other free Zen models may use feedback data. Ops marks these models `feedback_possible: true` and blocks them when `local_only: true` or `allow_feedback_models: false`.

## Day-1 verification status

- `opencode --version` executed: `1.18.3`.
- `opencode /connect` and `/models` were not executed because no account/key was provided.
- `docs/stall_log.md` contains the required test matrix.
