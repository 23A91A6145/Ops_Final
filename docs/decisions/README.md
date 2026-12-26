# Architecture Decision Records

| ADR | Title | Status |
|---|---|---|
| [0001](ADR-0001-evolve-existing-repo.md) | Evolve the existing repository | Accepted |
| [0002](ADR-0002-hybrid-frontend.md) | Hybrid frontend (vanilla + React) | Accepted |
| [0003](ADR-0003-sqlite-now-postgres-later.md) | SQLite now, PostgreSQL later, Alembic at P06 | Accepted |
| [0004](ADR-0004-modular-monolith-agent-state-machine.md) | Modular monolith + typed agent state machine | Accepted |
| [0005](ADR-0005-provider-agnostic-gateway.md) | Provider-agnostic gateway, free-first | Accepted |
| [0006](ADR-0006-security-untrusted-output-consent.md) | Untrusted output, consent, and allow-lists | Accepted |
| [0007](ADR-0007-api-boundaries.md) | Stable `/v1`, versioned `/api/v1` façade (reads + bounded idempotent run/approval writes implemented; repository cutover pending) | Accepted |
| [0008](ADR-0008-frontend-stack.md) | React/Vite/TS/Tailwind/Monaco with shared tokens | Accepted |

## When to add an ADR

Add a new record when a decision is hard to reverse, changes a trust boundary, data model, or
public API, or selects a dependency with long-term cost. Never rewrite an accepted ADR; supersede
it with a new one.
