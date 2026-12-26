# Architecture

This directory describes both the **implemented architecture** and the **target architecture** for
OPS Studio while respecting the existing implementation. OPS is a **modular monolith** with a
stable OpenAI-compatible boundary and a hybrid frontend (classic Studio at `/app`, React at `/next`).
Decisions are recorded in [`docs/decisions`](../decisions/).

Start here:

- [`current-state.md`](current-state.md) — evidence-based inventory of what is implemented today.
- [`target-state.md`](target-state.md) — intended production target, invariants, and remaining gaps.
- [`../../CLEANUP_PLAN.md`](../../CLEANUP_PLAN.md) — safe cleanup and reconciliation plan.

## Documents

1. [`system-context.md`](system-context.md) — actors, systems, trust boundaries.
2. [`components.md`](components.md) — backend/frontend module map and current-vs-target status.
3. [`data-model.md`](data-model.md) — persistence, ownership, migrations.
4. [`api-boundaries.md`](api-boundaries.md) — `/v1`, `/v1/ops`, `/api/v1` strategy and current status.
5. [`agent-runtime.md`](agent-runtime.md) — typed state machine, checkpoints, events.
6. [`provider-adapters.md`](provider-adapters.md) — capability contract and error model.
7. [`security-boundaries.md`](security-boundaries.md) — zones, threats, controls.
8. [`data-flows.md`](data-flows.md) — login, coding run, gated provider call.
9. [`DATABASE_ARCHITECTURE_DECISION.md`](DATABASE_ARCHITECTURE_DECISION.md) — SQLite-only runtime decision.

## Constraints

- **Evolve, don't rewrite** (ADR-0001). Existing tests and behaviour are preserved.
- **Hybrid frontend** (ADR-0002): the vanilla Studio at `/app` remains; React at `/next` is active
  for all documented routes, with classic Studio retained as fallback until full parity is reviewed.
- **SQLite now, PostgreSQL later only if verified** (ADR-0003); Alembic versions schema changes,
  while application persistence is raw `sqlite3` across domain stores. PostgreSQL is **not** a
  supported application runtime.
- **OpenAI-compatible first** (ADR-0007). Product endpoints live under `/v1/ops`; the `/api/v1`
  façade delegates to the same application services and provides read surfaces plus bounded
  idempotent run/approval mutations; remaining mutations and physical cutover remain pending.
- **No paid services** without explicit consent; mock/configured free/local providers are the
  tested default.

## Architecture invariants

1. Model output, tool output, uploads, and web content are **untrusted**.
2. Every routing decision yields an explain record.
3. Paid spend requires consent + cap; private paths never go to feedback/paid providers.
4. Filesystem and command execution are rooted, allow-listed, size/time capped, and audited.
5. Secrets never cross into the browser, logs, telemetry, or exports.
6. Every run is cancellable, resumable, and bounded.
