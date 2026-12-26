# PART_07 cost and privacy gate research

Date: 2026-12-01. Scope: paid consent, daily caps, private paths, and training-risk provider policy. Offline/mock-only.

## Verified sources

| Source | URL | Use |
|---|---|---|
| OWASP Top 10 for LLM Applications | https://genai.owasp.org/llm-top-10/ | Sensitive-information disclosure threat model. |
| OWASP logging cheat sheet | https://cheatsheetseries.owasp.org/cheatsheets/Logging_Cheat_Sheet.html | Redaction and safe audit records. |
| OpenAI API data usage policies | https://openai.com/policies/api-data-usage-policies/ | Business/API data-not-training baseline; still requires account review. |
| Ollama OpenAI compatibility | https://docs.ollama.com/api/openai-compatibility.md | Local endpoint assumption. |
| OpenCode Zen docs | https://opencode.ai/docs/zen | Free/feedback model caveats. |
| OpenRouter model metadata | https://openrouter.ai/docs/api-reference/models | Pricing field source for estimates. |
| Provider limits seed | `docs/research/provider_limits.md` | Reset and free-tier semantics. |

Local anchors: `src/ops/gate/cost_gate.py`; `src/ops/gate/privacy.py`; `src/ops/router/policy.py`; `src/ops/gateway/state.py`; `inputs/day07_inputs.md`.

## Cost gate design

Modes:

- `free_only`: paid models are always denied; consent cannot be granted.
- `ask_before_paid`: paid models require a valid session consent.
- `paid_allowed`: no per-session consent, but the daily cap still applies.

A `CostEstimate` uses catalogue or registry prices:

`cost_usd = prompt_tokens / 1000 * price_in + completion_tokens / 1000 * price_out`

Free models are always estimated at zero. Unknown prices are never treated as free for a paid model; the caller must supply known prices before a paid decision is allowed in production.

Consent is stored per session with `granted_at`, `expires_at`, and `cap_usd`. Spend records persist in `.ops/gate.json` and are summed by UTC day. If a run is active, `set_mode` refuses a mode change with `ModeChangeError`; this prevents silent policy drift mid-run.

## Privacy gate design

Provider training policy is one of:

- `no`: safe for private work when sourced and dated.
- `yes`: blocked for private work.
- `feedback`: blocked for private work and blocked generally unless `privacy.allow_feedback_models=true`.
- `unknown`: blocked for private work.

Private sessions allow only local providers or remote providers with a sourced `no` policy. `ops/private` always resolves to a local model. Paths are private when they match configured globs or contain `secret`, `private`, or `credential`; paths outside an explicit root are also fail-closed.

Defaults in code are conservative: `mock=no`, `ollama=unknown` until upstream terms are confirmed. A `provider_training.yaml` file can override defaults with `trains_on_prompts`, `source_url`, `verified_on`, and `note`.

## Free-model banner

When `privacy.banner_on_free=true`, a non-private, non-local request using a free model returns a short banner. If the provider policy is unknown or feedback, the banner says the policy is unverified or may use prompts for training and recommends `ops/private`.

## Residual risk

- Terms and pricing can change; stored values have `verified_on` and must be refreshed.
- Consent is an operator-level control, not a legal agreement.
- Local providers keep prompts on the device but may still be exposed to other local users.
- Cost estimates use predicted tokens, not provider billed tokens.
