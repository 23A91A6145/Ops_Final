# Database Architecture Decision

Date: 2026-12-19  
Status: **Accepted (project decision)**

## Decision

**SQLite is the only supported runtime database for OPS at this time.**  
PostgreSQL is **not supported** for application runtime. Existing Alembic migrations and the Postgres compose/script files may be used only for **migration smoke checks**; they do not constitute runtime support.

## Evidence

- Runtime stores use SQLite directly (`sqlite3`) across domain modules (auth, memory, workflows, index, approvals/history/checkpoints/data hub, etc.). See `src/ops/store/db.py` (placeholder), `src/ops/memory/*`, `src/ops/workflows/store.py`, `src/ops/index/store.py`, `src/ops/auth/service.py`.
- `ops db` CLI supports SQLite backup/integrity-check/restore; non-SQLite runtime operations are rejected for backup/restore.
- Alembic migrations exist (`migrations/versions/0001_legacy_baseline.py`, `0002_p06_ownership_and_entities.py`, `0003_optimizer_evaluations.py`) and were smoke-tested against SQLite; an ephemeral local Postgres container smoke (upgrade/downgrade/upgrade) was last exercised at `0002_p06_ownership_and_entities` during P13 hardening. `0003` adds idempotent optimizer evaluation tables with a data-preserving no-op downgrade and was verified on SQLite only (`test_optimizer_migration.py`). This is **migration smoke only**; PostgreSQL dialect execution of `0003` has not been rerun.
- No PostgreSQL application store implementation, connection pooling, concurrency validation, backup/restore automation, or production runtime verification exists.

## Consequences

- Do not claim PostgreSQL production/runtime support.
- Deployments must use SQLite with documented backup/restore procedures (`ops db backup`, `ops db integrity-check`, `ops db restore --yes`).
- Multi-instance/shared-state features (e.g. rate limiting) must not assume Postgres unless a real shared backend is implemented and verified.
- Future PostgreSQL support requires: explicit design, SQLAlchemy/driver strategy, migration verification on Postgres, runtime CRUD/concurrency tests, backup/restore drills, and rollout/rollback docs.

## Rollback

Documentation-only decision. Revert this file if project direction changes.
