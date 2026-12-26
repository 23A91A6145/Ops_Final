"""Legacy SQLite baseline: preserve existing domain tables.

The application creates these tables with ``CREATE TABLE IF NOT EXISTS`` at runtime. This
migration records that state for Alembic without dropping or rewriting user data; its downgrade
is deliberately a data-preserving no-op (base == legacy schema).
"""

from __future__ import annotations

from alembic import op

revision = "0001_legacy_baseline"
down_revision = None
branch_labels = None
depends_on = None

_LEGACY_DDL = (
    """
    CREATE TABLE IF NOT EXISTS tasks (
        task_id TEXT PRIMARY KEY,
        text TEXT NOT NULL,
        project_root TEXT NOT NULL,
        status TEXT NOT NULL,
        created_at TEXT NOT NULL,
        deadline TEXT,
        mode TEXT,
        privacy TEXT,
        plan_json TEXT NOT NULL,
        steps_json TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS task_files (
        task_id TEXT NOT NULL,
        name TEXT NOT NULL,
        stored_path TEXT NOT NULL,
        sha256 TEXT NOT NULL,
        kind TEXT NOT NULL,
        status TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS task_artifacts (
        task_id TEXT NOT NULL,
        name TEXT NOT NULL,
        path TEXT NOT NULL,
        PRIMARY KEY (task_id, name)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS checkpoints (
        checkpoint_id TEXT PRIMARY KEY,
        session_id TEXT NOT NULL,
        run_id TEXT NOT NULL,
        step_index INTEGER NOT NULL,
        created_at TEXT NOT NULL,
        state TEXT NOT NULL,
        summary TEXT NOT NULL,
        todos_json TEXT NOT NULL,
        files_json TEXT NOT NULL,
        patch_path TEXT,
        patch_sha256 TEXT,
        router_json TEXT NOT NULL,
        verification_json TEXT NOT NULL,
        payload_json TEXT NOT NULL
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_checkpoints_session_step "
    "ON checkpoints(session_id, step_index, created_at)",
)


def upgrade() -> None:
    for statement in _LEGACY_DDL:
        op.execute(statement)


def downgrade() -> None:
    return None
