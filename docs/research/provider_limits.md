# Provider limits and terms

Date verified: 2026-11-30. Limits change often; treat this as a seed dataset, not truth. Every production limit must live in `limits.yaml` with `source_url`, `verified_on`, confidence, and collected_at.

| Provider | Verified finding | Ops implication | Source | Confidence |
|---|---|---|---|---|
| OpenCode Zen | Free-tier chat models require OpenCode; Big Pickle endpoint is `https://opencode.ai/inference/openai/v1/chat/completions`; models endpoint is `https://opencode.ai/inference/v1/models` | Use OpenCode for Zen; raw gateway relay is UNKNOWN/disabled | `https://opencode.ai/docs/zen` | High |
| OpenCode Zen | Some free models may use chat data for feedback/training; Big Pickle is marked free input/output | Mark feedback models and block in private mode | `https://opencode.ai/docs/zen` | High |
| OpenCode providers | Current docs describe custom providers via `providers`, `package`, `settings.baseURL`, `models` | V2 config example needed; installed 1.18.3 uses legacy shape | `https://opencode.ai/docs/providers` | High |
| OpenRouter | `:free` models: 20 RPM and 50 RPD; 1000 RPD after at least 10 credits purchased | Good first fallback; failed attempts count | `https://openrouter.ai/docs/api/reference/limits` | High |
| OpenRouter | `GET /api/v1/key` exposes remaining credit/limit; `X-RateLimit-*` headers available | Tracker can poll key endpoint and parse headers | `https://openrouter.ai/docs/api/reference/limits` | High |
| OpenRouter | Extra keys or accounts do not raise rate limits; model-specific limits allow load sharing | Do not rotate keys; route across models instead | `https://openrouter.ai/docs/api/reference/limits` | High |
| Groq | Limits are org-level: RPM, RPD, TPM, TPD, ITPM, OTPM and hours/days depending model | Store multiple dimensions, not just RPD | `https://console.groq.com/docs/rate-limits` | High |
| Groq | Cached tokens do not count against token limits; 429 includes retry and rate-limit headers | Tracker should parse headers and avoid retry storms | `https://console.groq.com/docs/rate-limits` | High |
| Gemini | RPM/TPM/RPD are per project, not per API key; RPD resets midnight Pacific | Config must be project-scoped and record timezone reset | `https://ai.google.dev/gemini-api/docs/rate-limits` | High |
| Gemini | Spend-based limits: Tier 1 about $10/10min, Tier 2 $50, Tier 3 $200; 429 `RESOURCE_EXHAUSTED` | Free-only mode must block paid tiers unless user opts in | `https://ai.google.dev/gemini-api/docs/rate-limits` | Medium |
| NVIDIA NIM | Free prototype API up to 40 RPM for most models; no per-token billing stated | Useful free tier; verify model list before adapter | `https://build.nvidia.com/llms.txt` | Medium |
| Hugging Face | Official docs excerpt seen: Free users have no monthly credits; PRO/Team/Enterprise get $2/month credits | Earlier assumption of $0.10 monthly credits must be reverified before use | `https://huggingface.co/docs/inference-providers/pricing` | Medium |
| Cerebras | Public docs sparse or JS-rendered; no reliable limit extracted | Mark limits UNKNOWN and skip adapter until verified | `https://cloud.cerebras.ai/terms` | Low |

## Rules for `limits.yaml`

- `source_url` and `verified_on` are required.
- `confidence` is `high`, `medium`, or `low`.
- Missing values must be `UNKNOWN`, not zero.
- Free/paid and feedback/training flags are separate fields.
- Reset timezone and window are required when known.
- Do not infer that a limit is shared or separate without a source.
