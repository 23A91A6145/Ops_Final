# ADR-0007: API boundaries — stable `/v1`, versioned `/api/v1` façade

- **Status:** Accepted; P06 implemented typed reads. Bounded mutations for run creation and approval decisions with SQLite-backed `Idempotency-Key` replay were added 2026-12-20; remaining mutations and physical entity cutover are pending.
- **Date:** 2026-12-05

## Context

The OpenAI-compatible endpoints (`/v1/models`, `/v1/chat/completions`) must stay drop-in compatible.
Product features currently live under `/v1/ops/*`. The React app and future SDK need a stable,
typed, versioned contract.

## Decision

Keep `/v1` OpenAI-compatible and stable. Keep existing `/v1/ops/*` working. Introduce a versioned
`/api/v1` façade at P06 that **delegates to the same application services**; it must not duplicate
business logic. Use problem+json errors, cursor pagination, idempotency keys, and typed SSE events.

## Consequences

- One set of business services serves both surfaces.
- Compatibility tests protect `/v1` across refactors.
- Some `/v1/ops` shapes may be normalized in `/api/v1`; document mappings.
- Deprecations follow a documented window.

## Alternatives considered

- **Move everything to `/api/v1` immediately:** rejected — breaks existing clients and Studio.
- **Only `/v1/ops` forever:** rejected — no stable product contract for new clients.

## Evidence

`gateway/routes.py`, `gateway/studio.py`, `gateway/api_v1.py`, `gateway/idempotency.py`, `tasks/api.py`, `tests/unit/test_p06_data_api.py`, `tests/unit/test_api_v1_mutations.py`, `docs/architecture/api-boundaries.md`.
