# PART_04 cost-gate research

Date: 2026-11-30. Scope: cost controls research supporting later implementation. Detailed cost gates are planned for PART_07, not PART_04.

## Sources

| Source | URL | Use |
|---|---|---|
| OpenRouter models API reference | https://openrouter.ai/docs/api-reference/models | Model metadata and pricing fields. |
| OpenRouter models documentation | https://openrouter.ai/docs/models | Model availability and provider metadata. |
| OpenRouter API overview | https://openrouter.ai/docs/api_reference/overview | Request/response and usage accounting behavior. |
| OpenRouter FAQ | https://openrouter.ai/docs/faq | Free/paid model behavior and account-level caveats. |
| OpenRouter limits | https://openrouter.ai/docs/api_reference/limits | Provider limit semantics. |
| OpenRouter home | https://openrouter.ai | General service documentation entry point. |

## Findings

- Pricing is provider/model-specific and changes; Ops must store source URL, effective date, confidence, and snapshot hash rather than hardcoding prices.
- Usage accounting should be reconciled after responses; preflight estimates reduce surprises but are not authoritative.
- Unknown prices must fail closed for paid inference in a system whose default is free/local-only.
- Cloud inference should never be enabled implicitly; paid calls require explicit consent and auditable policy records.
- Prompt and completion text must never be written to cost logs.

## Recommended defaults for later PART_07 implementation

| Setting | Default |
|---|---|
| Cloud inference | Disabled |
| Local Ollama | Enabled when configured |
| Unknown paid price | Deny |
| Per-request paid cap | $0.10 |
| Monthly paid budget | $5.00 |
| Alerts | 50%, 80%, 95% of budget |
| Paid providers | Explicit allowlist only |
| Prompt/completion logging | Never |

## Design sketch

1. Resolve model/provider pricing snapshot.
2. Estimate upper-bound cost from exact token counting and reserved output tokens.
3. Atomically reserve budget under an idempotency key.
4. Call provider.
5. Reconcile actual usage and release unused reservation.
6. Append an audit event with provider/model, token counts, cost, decision, and source snapshot only.

## Day 4 decision

Do not implement cost gates in PART_04. The detailed contract belongs to `plan/PART_07.md`. Day 4 will only ensure uploads/indexing do not make network calls or provider requests.
