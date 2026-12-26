# Competitor and adjacent-tool matrix

Date: 2026-11-30. URLs are sources or official docs. "UNKNOWN" means not verified in this research pass.

| Tool | What it does | Strength | Gap Ops covers | Source |
|---|---|---|---|---|
| OpenCode | Terminal coding agent with providers/models and Zen free tiers | Excellent agent UX, free Big Pickle route | No persistent quota/deadline planner or verified handoff routing | `https://opencode.ai/docs/zen` |
| OpenRouter | Unified API and free `:free` models | Many models, published limits | Does not route by remaining quota across providers or preserve agent state | `https://openrouter.ai/docs/api/reference/limits` |
| Portkey | Gateway, observability, routing for LLM apps | Mature enterprise gateway | Not coding-agent deadline/quota-first; pricing and setup UNKNOWN | `https://docs.portkey.ai/` |
| LiteLLM | Proxy for many LLM APIs | Broad provider support, local proxy | Routing is rules/cost oriented, not quota-expiry plus verifier feedback | `https://docs.litellm.ai/` |
| Martian | Model router for apps | Managed routing | Not a local coding-agent control plane; terms/pricing UNKNOWN | `https://www.martian.ai/` |
| RouteLLM | Open-source research router | Strong research baseline | No daily quota, privacy, handoff, or test verification | `https://github.com/lm-sys/RouteLLM` |
| Not Diamond | Model selection product | Automatic selection | Not quota/deadline local orchestration; details UNKNOWN | `https://www.notdiamond.ai/` |
| Unify | Multi-model API/logging | Model comparison and unified access | Not stall recovery or local verification loop | `https://unify.ai/` |
| Requesty | Unified LLM gateway | Gateway and observability | Not deadline planner; details UNKNOWN | `https://requesty.ai/` |
| Continue | Open-source AI code assistant | Editor-native, local config | No cross-agent quota planner or handoff verifier | `https://docs.continue.dev/` |

## Positioning

Ops is not "another model gateway". Its wedge is **completion under limits for coding agents**: quota expiry, reset timing, privacy, cost consent, execution feedback, and verified handoff.

## Messaging guardrail

Do not claim Ops is better than these tools. Say Ops complements them and is early-stage research software.
