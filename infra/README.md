# Infrastructure

Infrastructure is intentionally minimal for the ₹0 MVP. This directory holds local, optional
services and notes for later stages. Nothing here runs by default.

## Now

- Local gateway + SQLite + Vite dev server. No containers required.
- `scripts/dev.sh` starts the gateway and the React app.

## Later

- `compose/postgres.yml` — optional local PostgreSQL for P06 migration testing.
- P06: Alembic migrations must run on SQLite and PostgreSQL in CI.
- P14: production deployment guide, backups, and restore verification.

## Rules

- No paid infrastructure in the default path.
- No secrets in this directory or in compose files; use environment variables.
- Every service added here must be free/open-source and documented in `docs/`.
