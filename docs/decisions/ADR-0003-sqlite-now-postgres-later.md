# ADR-0003: SQLite now, PostgreSQL later, Alembic at P06

- **Status:** Accepted
- **Date:** 2026-12-05

## Context

Persistence currently uses raw `sqlite3` across per-domain stores (`auth`, `tasks`, `checkpoints`,
`quota`, `catalog`, `index`). SQLAlchemy is declared in `pyproject.toml` but unused; there is no
Alembic and no tenancy columns. The program targets multi-user accounts and PostgreSQL.

## Decision

Keep SQLite as the default for local/MVP use. Introduce SQLAlchemy models and Alembic migrations at
**P06** with an additive, baseline-first strategy. Design dialect-neutral models so a PostgreSQL
deployment is a configuration/migration step, not a rewrite. Do not switch storage mid-stage.

## Consequences

- Existing stores keep working during the transition.
- Tenancy columns (`organization_id`, `workspace_id`, `user_id`) are added with backfill before
  becoming `NOT NULL`.
- CI must run migrations on both SQLite and Postgres; `upgrade`/`downgrade` must round-trip.
- Raw-SQLite paths are gradually moved behind repositories, not rewritten in place.

## Alternatives considered

- **Postgres immediately (P01):** rejected — outside the docs-only batch, adds infra cost.
- **Keep raw `sqlite3` forever:** rejected — blocks multi-tenant, migrations, and Postgres.

## Evidence

`src/ops/*/store.py`, `handoff/checkpoint.py`, `tasks/api.py`, `auth/service.py`, `pyproject.toml`.
