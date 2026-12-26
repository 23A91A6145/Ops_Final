# Routing and "why this model"

Ops picks a model per request, not per repository. Every decision writes an explain record
that never stores prompt text.

## Virtual model aliases

| Alias | Intent |
|---|---|
| `auto` | best allowed model for the task, quota, and deadline |
| `private` | local-only routing; fails closed if no local model is available |
| `cheap` | cheapest allowed model |
| `fast` | lowest-latency allowed model |

## Decision order

1. **Hard constraints**: privacy, required tool support, enabled providers, readiness.
2. **Score**: priors, fit, quota headroom, latency, cost, preference, expiry, exploration.
3. **Bandit**: explore/exploit using verifier outcomes, guarded by the hard constraints.

Cascade and escalation can move to a stronger allowed model when verification fails. Handoff
checkpoints make a switch resumable.

## Inspect decisions

```bash
ops explain --last
ops explain --session <session_id>
ops explain --request <request_id>
curl -sS 'http://127.0.0.1:8787/v1/ops/decisions?limit=5'
```

Response headers on chat requests include `x-ops-model` (selected model) and `x-ops-reason`
(human-readable selection or switch reason). The response body includes an `ops` object with
provider, model, reason, switches, rate-limit data, classification, cascade levels, scoring
terms, dropped candidates, and a verification summary.

## Honest note

Routing is evaluated with a synthetic replay harness. The current result is a **no-win** result
for the pre-registered target, so do not present routing as a proven improvement over a strong
single model. See [Limitations](limitations.html).

## Related

- [Deadline planner](deadline.html) for time-aware scheduling.
- [Providers](providers.html) for enabling models.
- [API reference](api.html) for decision endpoints.
