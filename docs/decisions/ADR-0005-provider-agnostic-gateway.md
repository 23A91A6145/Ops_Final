# ADR-0005: Provider-agnostic gateway, free-first

- **Status:** Accepted
- **Date:** 2026-12-05

## Context

Every configured provider in `ops.yaml` is already accessed via an OpenAI-compatible adapter
(ollama, openrouter, groq, gemini, nvidia, huggingface, cerebras, zen). The product must not lock
into one vendor and must cost ₹0 by default.

## Decision

Keep a **provider-agnostic** adapter contract (`chat`, `stream`, `list_models`, `capabilities`,
`health`) with a declared capability matrix and typed errors. Default to **free/local** providers
(`ollama`, mock); `free_only: true`, `daily_paid_cap_usd: 0.0`, `require_paid_consent: true`.
Never silently fall back from free to paid. Add providers by implementing the contract, not by
special-casing the router.

## Consequences

- Router and UI are vendor-neutral; capability gaps produce explicit errors.
- Paid use requires consent and a cap; private content never goes to feedback/training providers.
- Adapters are contract-tested against a mock server; live calls stay opt-in.
- Provider quirks are isolated inside adapters.

## Alternatives considered

- **Single-provider integration:** rejected — lock-in, worse free-tier resilience.
- **Paid-first routing:** rejected — violates the ₹0 constraint and trust model.

## Evidence

`src/ops/providers/{base,openai_compatible,mock,registry,urls}.py`, `ops.yaml.example`.
