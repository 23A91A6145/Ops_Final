"""Version the optimizer evaluation tables already created by ``EvaluationStore``.

The store initializes these tables idempotently at runtime for existing SQLite databases.
This revision records the same schema with Alembic, skips tables that already exist, ensures
missing indexes, and never drops user evaluation records on downgrade.
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0003_optimizer_evaluations"
down_revision = "0002_p06_ownership_and_entities"
branch_labels = None
depends_on = None

_EVALUATION_INDEXES = (
    ("ix_optimizer_evaluations_workspace", ("workspace_id", "created_at")),
    ("ix_optimizer_evaluations_status", ("status",)),
)
_RESULT_INDEXES = (("ix_optimizer_evaluation_results_eval", ("eval_id", "id")),)


def _existing_tables() -> set[str]:
    return {str(name) for name in sa.inspect(op.get_bind()).get_table_names()}


def _create_evaluation_tables(existing: set[str]) -> None:
    if "optimizer_evaluations" not in existing:
        op.create_table(
            "optimizer_evaluations",
            sa.Column("eval_id", sa.Text(), primary_key=True),
            sa.Column("workspace_id", sa.Text(), nullable=True),
            sa.Column("user_id", sa.Text(), nullable=True),
            sa.Column("task_type", sa.Text(), nullable=False),
            sa.Column("benchmark_version", sa.Text(), nullable=False),
            sa.Column("status", sa.Text(), nullable=False),
            sa.Column("live", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("models_json", sa.Text(), nullable=False, server_default="[]"),
            sa.Column("summary_json", sa.Text(), nullable=True),
            sa.Column("error", sa.Text(), nullable=True),
            sa.Column("created_at", sa.Text(), nullable=False),
            sa.Column("started_at", sa.Text(), nullable=True),
            sa.Column("completed_at", sa.Text(), nullable=True),
            sa.Column("updated_at", sa.Text(), nullable=False),
        )
    if "optimizer_evaluation_results" not in existing:
        op.create_table(
            "optimizer_evaluation_results",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column(
                "eval_id",
                sa.Text(),
                sa.ForeignKey("optimizer_evaluations.eval_id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column("task_id", sa.Text(), nullable=False),
            sa.Column("model_id", sa.Text(), nullable=False),
            sa.Column("provider", sa.Text(), nullable=False),
            sa.Column("success", sa.Integer(), nullable=False),
            sa.Column("correctness_score", sa.Float(), nullable=False),
            sa.Column("tool_success", sa.Integer(), nullable=False),
            sa.Column("latency_ms", sa.Float(), nullable=False),
            sa.Column("cost_usd", sa.Float(), nullable=True),
            sa.Column("error_message", sa.Text(), nullable=True),
            sa.Column("output_hash", sa.Text(), nullable=True),
            sa.Column("created_at", sa.Text(), nullable=False),
        )


def _ensure_indexes(table: str, indexes: tuple[tuple[str, tuple[str, ...]], ...]) -> None:
    existing = {str(item["name"]) for item in sa.inspect(op.get_bind()).get_indexes(table)}
    for name, columns in indexes:
        if name not in existing:
            op.create_index(name, table, list(columns))


def upgrade() -> None:
    _create_evaluation_tables(_existing_tables())
    _ensure_indexes("optimizer_evaluations", _EVALUATION_INDEXES)
    _ensure_indexes("optimizer_evaluation_results", _RESULT_INDEXES)


def downgrade() -> None:
    """Preserve evaluation tables and records; they predate tracked Alembic schema."""
    return None
