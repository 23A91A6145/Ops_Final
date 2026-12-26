# PostgreSQL Verification Report

Date: 2026-12-20  
Status: **NOT SUPPORTED FOR RUNTIME (project decision)** / migration smoke only

## Decision
SQLite is the only supported runtime DB. See `docs/architecture/DATABASE_ARCHITECTURE_DECISION.md`.

## Evidence
- `infra/compose/postgres.yml` and `scripts/check_postgres.py` exist.
- Fresh local migration smoke on 2026-12-20 against ephemeral `postgres:16-alpine`:
  `OPS_TEST_POSTGRES_URL=postgresql+psycopg://ops:ops@127.0.0.1:55432/ops .venv/bin/python scripts/check_postgres.py --report build/load/postgres_migration.json`
  passed `alembic upgrade head`, `alembic downgrade base`, `alembic upgrade head`, verified
  `alembic current` at `0002_p06_ownership_and_entities` and verified tables
  `projects`, `organizations`, `sessions`, `checkpoints`, `tasks`. Credentials are redacted in the
  JSON report.
- On 2026-12-21 the smoke was rerun for current head `0003_optimizer_evaluations`: revision `0003_optimizer_evaluations`, required tables including `optimizer_evaluations` and `optimizer_evaluation_results`.
- An explicit disposable PostgreSQL `0002→0003` check also passed: upgrade to `0002`, manually create runtime optimizer tables with one evaluation and one result row, `alembic upgrade head` (index set created, rows preserved), rerun `upgrade head` (idempotent), `alembic downgrade 0002` (data-preserving no-op for optimizer tables), and `alembic upgrade head` again (rows still present).
- **Revision `0003_optimizer_evaluations` (current head, added 2026-12-21):** `scripts/check_postgres.py` now expects head `0003_optimizer_evaluations` and tables `optimizer_evaluations` / `optimizer_evaluation_results`. SQLite upgrade, downgrade, and existing-record preservation are verified by `tests/unit/test_optimizer_migration.py`; the PostgreSQL smoke above was **not rerun** for `0003`.
- CI now includes a `postgres` job with a `postgres:16-alpine` service that installs
  `.[dev,postgres]`, runs the same smoke script, and uploads `postgres-migration-proof`.
  GitHub Actions execution is not verified locally.
- This proves migration scripts can run on a clean PostgreSQL instance, **not** application
  runtime compatibility.
- Application runtime/storage is SQLite-centric (`sqlite3` stores, `ops db`
  backup/restore/integrity for SQLite only).

## Not verified / not supported
- App runtime on PostgreSQL
- Concurrency/transaction behavior on PostgreSQL
- Backup/restore/rollback for PostgreSQL
- Production deployment with PostgreSQL

## Recommendation
Do not deploy with PostgreSQL. If required later, treat as a separate project phase with design + implementation + tests + ops runbook.
