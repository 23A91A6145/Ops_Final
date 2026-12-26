# Data model and migrations

## 1. Current persistence (as implemented)

Runtime storage remains **raw `sqlite3`**, split across per-domain stores (no second ORM was
introduced). Alembic + SQLAlchemy DDL are used only for versioned schema migration of
`.ops/ops.db`; application reads/writes continue through the existing services.

| Database file | Tables | Owner |
|---|---|---|
| `.ops/ops.db` | tasks/files/artifacts, checkpoints, quota state/events, catalog models, approvals, workspace changes, P06 entity tables, `optimizer_evaluations`, `optimizer_evaluation_results` | `tasks/api.py`, `handoff/checkpoint.py`, `quota/store.py`, `catalog/store.py`, `agents/approvals.py`, `agents/workspace_history.py` |
| `.ops/auth.db` | users, sessions, workspaces, memberships, auth tokens, login failures, audit/deletion events, meta | `auth/service.py` |
| `.ops/data_hub.db` | Data Hub records | `hub/store.py` |
| `.ops/index.sqlite` | files, chunks, embeddings, FTS5 tables | `index/retrieve.py` |
| `.ops/project_memory.db` | project_memories | `memory/project.py` |
| `.ops/workflows.db` | workflows, workflow_tasks, workflow_citations, workflow_gates | `workflows/store.py` |
| `.ops/memory` | Session-scoped memory files | `memory/files.py` |
| `.ops/keys`, `.ops/uploads`, `.ops/*.jsonl` | Key references, uploads, explain/router-lab/verification logs | `secrets/*`, `uploads/*`, `router/explain.py`, `router/lab.py`, `telemetry/*` |

P06 closed the ownership gap: `tasks` and `checkpoints` carry `organization_id`, `workspace_id`,
`user_id`, and `updated_at`, populated from the authenticated session; legacy rows are backfilled
to the default org/workspace. Schema changes are now versioned in `migrations/versions`.

## 2. Entity model (P06 baseline)

```mermaid
erDiagram
  ORGANIZATION ||--o{ WORKSPACE : contains
  WORKSPACE ||--o{ PROJECT : contains
  ORGANIZATION ||--o{ USER : has
  USER ||--o{ MEMBERSHIP : joins
  WORKSPACE ||--o{ MEMBERSHIP : grants
  USER ||--o{ SESSION : owns
  PROJECT ||--o{ REPOSITORY : maps
  PROJECT ||--o{ CONVERSATION : hosts
  CONVERSATION ||--o{ MESSAGE : contains
  CONVERSATION ||--o{ RUN : spawns
  RUN ||--o{ RUN_STEP : records
  RUN ||--o{ CHECKPOINT : saves
  RUN ||--o{ APPROVAL : requires
  RUN ||--o{ GIT_CHANGE : produces
  RUN ||--o{ TEST_RESULT : verifies
  RUN ||--o{ ROUTING_DECISION : explains
  PROVIDER ||--o{ MODEL : serves
  MODEL ||--o{ MODEL_CAPABILITY : declares
  ROUTING_DECISION }o--|| MODEL : selects
  USER ||--o{ MEMORY : scopes
  PROJECT ||--o{ MEMORY : scopes
  USER ||--o{ AUDIT_EVENT : triggers
  RUN ||--o{ USAGE_LEDGER : bills
```

### Core columns (minimum)

- **Ownership:** every tenant-scoped row carries `organization_id`, `workspace_id`, `user_id`
  (nullable only for system rows) and `created_at`/`updated_at`.
- **RUN:** `status`, `mode`, `privacy`, `deadline`, `cost_estimate`, `cost_actual`, `trace_id`.
- **ROUTING_DECISION:** `chosen_model`, `reason`, `candidates_json`, `budget_state`,
  `privacy_state`, `fallback_chain_json`.
- **APPROVAL:** `kind` (paid/mutation/git/deploy), `state`, `requested_by`, `decided_by`,
  `decided_at`, `reason`.
- **AUDIT_EVENT:** append-only; `actor`, `action`, `target`, `outcome`, `metadata_redacted`.
- **MEMORY:** `scope` (user/project), `kind`, `content_redacted`, `source`, `expires_at`.
- **USAGE_LEDGER:** `provider`, `model`, `tokens_in`, `tokens_out`, `cost`, `occurred_at`.

### Indexes and retention

- Top queries: run-by-project, messages-by-conversation, decisions-by-run, usage-by-workspace/day.
  Index `(workspace_id, created_at)` and foreign-key columns.
- Retention: sessions expire; checkpoints/patch blobs pruned by age; audit retained longer;
  memory deleted on user/account deletion; exports redacted by default.
- Secrets never in the database; only references to keyring entries.

## 3. Migration strategy (implemented)

1. **Baseline:** `0001_legacy_baseline` records the existing SQLite tables with idempotent DDL;
   its downgrade is a data-preserving no-op (base == legacy schema).
2. **Additive:** `0002_p06_ownership_and_entities` adds ownership columns to `tasks` and
   `checkpoints`, backfills defaults, and creates the target entity tables and indexes. Its
   downgrade removes only P06 objects and preserves legacy rows.
3. **Additive optimizer schema:** `0003_optimizer_evaluations` (head) creates
   `optimizer_evaluations`, `optimizer_evaluation_results`, and their indexes if missing. It is
   idempotent for databases where `EvaluationStore` already created the tables; its downgrade is
   a deliberate data-preserving no-op because the records predate tracked migration ownership.
4. **Runtime compatibility:** services add missing ownership columns defensively, so an
   unmigrated legacy database keeps working; `ops db upgrade` is the supported way to apply
   schema revisions.
5. **Commands:** `ops db upgrade|downgrade|current --config <file>`; `OPS_DATABASE_URL` overrides
   the URL for direct Alembic runs.
6. **Verification:** `tests/unit/test_p06_data_api.py` asserts clean-DB `upgrade head` →
   `downgrade base` → `upgrade head`, table/column presence, and legacy row preservation.
   `tests/unit/test_optimizer_migration.py` verifies fresh-schema creation, existing record
   preservation, partial runtime schema completion, and data-preserving downgrade.
   `scripts/check_postgres.py` was rerun at head `0003_optimizer_evaluations`, and an explicit
   disposable PostgreSQL `0002→0003` idempotency/data-preservation check passed.
   PostgreSQL dialect runtime remains unsupported (see P14).

## 4. Current → target mapping

| Current | Target |
|---|---|
| `users` | `USER` + `MEMBERSHIP` → `WORKSPACE` |
| `sessions` | `SESSION` (user-scoped, expiring) |
| `tasks` | `RUN` + `RUN_STEP` |
| `task_files`, uploads | `MESSAGE`/attachment refs + object metadata |
| `checkpoints` | `CHECKPOINT` (FK to `RUN`) |
| `quota_state`/`quota_events` | `USAGE_LEDGER` + quota counters |
| `catalog_models` | `PROVIDER`/`MODEL`/`MODEL_CAPABILITY` |
| `files`/`chunks`/`embeddings` | `MEMORY`/index tables scoped to project |

P06 read mapping: `/api/v1/runs` maps the legacy `tasks` table, `/api/v1/conversations` and
`/api/v1/conversations/{id}/messages` map task text to conversation/message read models, and
`/api/v1/checkpoints` maps the checkpoint store. Physical cutover to the new `runs`/
`conversations`/`messages` tables is deliberately deferred until a domain is moved behind a
repository; no duplicate write path was introduced.

## 5. Invariants

- No cross-tenant reads/writes; enforce in queries **and** tests.
- All timestamps stored UTC; render in local time in the UI.
- Every state-changing run action writes an audit event.
- Migrations are code-reviewed and reversible, or documented data-preserving no-ops where runtime-created tables predate Alembic ownership.
