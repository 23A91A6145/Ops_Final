"""P06 target entities, ownership columns, and tenant indexes.

Existing legacy stores stay in place. Ownership columns are added additively to ``tasks`` and
``checkpoints`` and backfilled to the default organization/workspace; the full entity model is
created alongside them. The downgrade removes only P06 objects, leaving legacy data intact.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

import sqlalchemy as sa
from alembic import op

revision = "0002_p06_ownership_and_entities"
down_revision = "0001_legacy_baseline"
branch_labels = None
depends_on = None

DEFAULT_ORG = "org_default"
DEFAULT_WORKSPACE = "workspace_default"
DEFAULT_USER = "system"

_OWNED_TABLES = (
    "tasks",
    "checkpoints",
)
_TIMESTAMP_DEFAULT = sa.text("CURRENT_TIMESTAMP")


def _columns() -> list[sa.Column[Any]]:
    return [
        sa.Column("created_at", sa.Text(), nullable=False, server_default=_TIMESTAMP_DEFAULT),
        sa.Column("updated_at", sa.Text(), nullable=False, server_default=_TIMESTAMP_DEFAULT),
    ]


def _entity(
    *,
    user: bool = True,
    project: bool = False,
    conversation: bool = False,
    run: bool = False,
) -> list[sa.Column[Any]]:
    columns: list[sa.Column[Any]] = [
        sa.Column("id", sa.Text(), primary_key=True),
        sa.Column(
            "organization_id",
            sa.Text(),
            nullable=False,
            server_default=DEFAULT_ORG,
        ),
        sa.Column(
            "workspace_id",
            sa.Text(),
            nullable=False,
            server_default=DEFAULT_WORKSPACE,
        ),
    ]
    if user:
        columns.append(sa.Column("user_id", sa.Text(), nullable=True))
    if project:
        columns.append(
            sa.Column(
                "project_id",
                sa.Text(),
                sa.ForeignKey("projects.id", ondelete="CASCADE"),
                nullable=True,
            )
        )
    if conversation:
        columns.append(
            sa.Column(
                "conversation_id",
                sa.Text(),
                sa.ForeignKey("conversations.id", ondelete="CASCADE"),
                nullable=True,
            )
        )
    if run:
        columns.append(
            sa.Column(
                "run_id",
                sa.Text(),
                sa.ForeignKey("runs.id", ondelete="CASCADE"),
                nullable=True,
            )
        )
    columns.extend(_columns())
    return columns


def _specs() -> list[tuple[str, list[Any], list[tuple[str, tuple[str, ...]]]]]:
    specs: list[tuple[str, list[Any], list[tuple[str, tuple[str, ...]]]]] = [
        (
            "organizations",
            [
                sa.Column("id", sa.Text(), primary_key=True),
                sa.Column("name", sa.Text(), nullable=False),
                *_columns(),
            ],
            [],
        ),
        (
            "workspaces",
            [
                *_entity(user=False),
                sa.Column("name", sa.Text(), nullable=False),
                sa.Column("owner_id", sa.Text(), nullable=True),
            ],
            [("ix_workspaces_org_created", ("organization_id", "created_at"))],
        ),
        (
            "users",
            [
                *_entity(user=False),
                sa.Column("email", sa.Text(), nullable=False),
                sa.Column("display_name", sa.Text(), nullable=True),
                sa.Column("role", sa.Text(), nullable=False, server_default="viewer"),
                sa.UniqueConstraint("email", name="uq_users_email"),
            ],
            [("ix_users_workspace", ("workspace_id",))],
        ),
        (
            "memberships",
            [
                *_entity(),
                sa.Column("role", sa.Text(), nullable=False, server_default="viewer"),
                sa.Column("state", sa.Text(), nullable=False, server_default="active"),
            ],
            [("ix_memberships_user", ("user_id", "workspace_id"))],
        ),
        (
            "sessions",
            [
                *_entity(),
                sa.Column("token_hash", sa.Text(), nullable=False),
                sa.Column("csrf_hash", sa.Text(), nullable=True),
                sa.Column("expires_at", sa.Text(), nullable=True),
                sa.UniqueConstraint("token_hash", name="uq_sessions_token_hash"),
            ],
            [("ix_sessions_user", ("user_id", "expires_at"))],
        ),
        (
            "projects",
            [
                *_entity(),
                sa.Column("name", sa.Text(), nullable=False),
                sa.Column("root_path", sa.Text(), nullable=False),
            ],
            [("ix_projects_workspace", ("workspace_id", "created_at"))],
        ),
        (
            "repositories",
            [
                *_entity(project=True),
                sa.Column("remote_url", sa.Text(), nullable=True),
                sa.Column("default_branch", sa.Text(), nullable=True),
            ],
            [("ix_repositories_project", ("project_id",))],
        ),
        (
            "conversations",
            [
                *_entity(project=True),
                sa.Column("title", sa.Text(), nullable=True),
            ],
            [("ix_conversations_workspace", ("workspace_id", "created_at"))],
        ),
        (
            "messages",
            [
                *_entity(conversation=True),
                sa.Column("role", sa.Text(), nullable=False),
                sa.Column("content_redacted", sa.Text(), nullable=False),
                sa.Column("attachments_json", sa.Text(), nullable=True),
            ],
            [("ix_messages_conversation", ("conversation_id", "created_at"))],
        ),
        (
            "runs",
            [
                *_entity(project=True, conversation=True),
                sa.Column("status", sa.Text(), nullable=False, server_default="ready"),
                sa.Column("mode", sa.Text(), nullable=True),
                sa.Column("privacy", sa.Text(), nullable=True),
                sa.Column("deadline", sa.Text(), nullable=True),
                sa.Column("cost_estimate", sa.Text(), nullable=True),
                sa.Column("cost_actual", sa.Text(), nullable=True),
                sa.Column("trace_id", sa.Text(), nullable=True),
            ],
            [("ix_runs_workspace", ("workspace_id", "created_at"))],
        ),
        (
            "run_steps",
            [
                *_entity(run=True),
                sa.Column("step_index", sa.Integer(), nullable=False),
                sa.Column("kind", sa.Text(), nullable=False),
                sa.Column("status", sa.Text(), nullable=False),
                sa.Column("payload_json", sa.Text(), nullable=True),
            ],
            [("ix_run_steps_run", ("run_id", "step_index"))],
        ),
        (
            "approvals",
            [
                *_entity(run=True),
                sa.Column("kind", sa.Text(), nullable=False),
                sa.Column("state", sa.Text(), nullable=False, server_default="pending"),
                sa.Column("requested_by", sa.Text(), nullable=True),
                sa.Column("decided_by", sa.Text(), nullable=True),
                sa.Column("decided_at", sa.Text(), nullable=True),
                sa.Column("reason", sa.Text(), nullable=True),
            ],
            [("ix_approvals_run", ("run_id", "created_at"))],
        ),
        (
            "git_changes",
            [
                *_entity(run=True),
                sa.Column("path", sa.Text(), nullable=False),
                sa.Column("change_type", sa.Text(), nullable=False),
                sa.Column("patch_sha256", sa.Text(), nullable=True),
            ],
            [("ix_git_changes_run", ("run_id", "created_at"))],
        ),
        (
            "test_results",
            [
                *_entity(run=True),
                sa.Column("command", sa.Text(), nullable=False),
                sa.Column("exit_code", sa.Integer(), nullable=True),
                sa.Column("summary_json", sa.Text(), nullable=True),
            ],
            [("ix_test_results_run", ("run_id", "created_at"))],
        ),
        (
            "routing_decisions",
            [
                *_entity(run=True),
                sa.Column("chosen_model", sa.Text(), nullable=True),
                sa.Column("reason", sa.Text(), nullable=False),
                sa.Column("candidates_json", sa.Text(), nullable=True),
                sa.Column("budget_state", sa.Text(), nullable=True),
                sa.Column("privacy_state", sa.Text(), nullable=True),
                sa.Column("fallback_chain_json", sa.Text(), nullable=True),
            ],
            [("ix_routing_decisions_run", ("run_id", "created_at"))],
        ),
        (
            "providers",
            [
                sa.Column("id", sa.Text(), primary_key=True),
                *_columns(),
                sa.Column("kind", sa.Text(), nullable=False),
                sa.Column("enabled", sa.Integer(), nullable=False, server_default="0"),
            ],
            [],
        ),
        (
            "models",
            [
                sa.Column("id", sa.Text(), primary_key=True),
                *_columns(),
                sa.Column(
                    "provider_id",
                    sa.Text(),
                    sa.ForeignKey("providers.id", ondelete="CASCADE"),
                    nullable=False,
                ),
                sa.Column("model_key", sa.Text(), nullable=False),
                sa.Column("context_tokens", sa.Integer(), nullable=True),
                sa.Column("input_modalities", sa.Text(), nullable=True),
                sa.Column("tool_support", sa.Integer(), nullable=False, server_default="0"),
                sa.Column("streaming", sa.Integer(), nullable=False, server_default="0"),
                sa.Column("structured_output", sa.Integer(), nullable=False, server_default="0"),
                sa.Column("cost_in_usd_per_1k", sa.Numeric(12, 6), nullable=True),
                sa.Column("cost_out_usd_per_1k", sa.Numeric(12, 6), nullable=True),
                sa.Column("free_tier", sa.Integer(), nullable=False, server_default="0"),
                sa.Column("availability", sa.Text(), nullable=False, server_default="unknown"),
                sa.Column("last_verified_at", sa.Text(), nullable=True),
                sa.UniqueConstraint("provider_id", "model_key", name="uq_models_provider_key"),
            ],
            [("ix_models_provider", ("provider_id", "model_key"))],
        ),
        (
            "model_capabilities",
            [
                sa.Column("id", sa.Text(), primary_key=True),
                *_columns(),
                sa.Column(
                    "model_id",
                    sa.Text(),
                    sa.ForeignKey("models.id", ondelete="CASCADE"),
                    nullable=False,
                ),
                sa.Column("capability", sa.Text(), nullable=False),
                sa.Column("value", sa.Text(), nullable=True),
            ],
            [("ix_model_capabilities_model", ("model_id", "capability"))],
        ),
        (
            "memories",
            [
                *_entity(project=True),
                sa.Column("scope", sa.Text(), nullable=False, server_default="user"),
                sa.Column("kind", sa.Text(), nullable=False),
                sa.Column("content_redacted", sa.Text(), nullable=False),
                sa.Column("source", sa.Text(), nullable=True),
                sa.Column("expires_at", sa.Text(), nullable=True),
            ],
            [("ix_memories_scope", ("workspace_id", "scope", "created_at"))],
        ),
        (
            "audit_events",
            [
                *_entity(user=False),
                sa.Column("actor_id", sa.Text(), nullable=True),
                sa.Column("action", sa.Text(), nullable=False),
                sa.Column("target", sa.Text(), nullable=True),
                sa.Column("outcome", sa.Text(), nullable=False, server_default="success"),
                sa.Column("metadata_redacted", sa.Text(), nullable=True),
            ],
            [("ix_audit_events_workspace", ("workspace_id", "created_at"))],
        ),
        (
            "usage_ledger",
            [
                *_entity(run=True),
                sa.Column("provider", sa.Text(), nullable=False),
                sa.Column("model", sa.Text(), nullable=False),
                sa.Column("tokens_in", sa.Integer(), nullable=False, server_default="0"),
                sa.Column("tokens_out", sa.Integer(), nullable=False, server_default="0"),
                sa.Column("cost", sa.Numeric(12, 6), nullable=False, server_default="0"),
                sa.Column(
                    "occurred_at", sa.Text(), nullable=False, server_default=_TIMESTAMP_DEFAULT
                ),
            ],
            [("ix_usage_ledger_workspace", ("workspace_id", "occurred_at"))],
        ),
    ]
    return specs


def _table_names() -> list[str]:
    return [name for name, _, _ in _specs()]


def _existing_tables() -> set[str]:
    return {str(name) for name in sa.inspect(op.get_bind()).get_table_names()}


def _quote(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def _add_ownership(table: str) -> None:
    existing = {str(item["name"]) for item in sa.inspect(op.get_bind()).get_columns(table)}
    now = datetime.now(UTC).isoformat()
    additions = (
        ("organization_id", DEFAULT_ORG),
        ("workspace_id", DEFAULT_WORKSPACE),
        ("user_id", DEFAULT_USER),
        ("updated_at", now),
    )
    missing = [(name, default) for name, default in additions if name not in existing]
    if not missing:
        return
    if op.get_bind().dialect.name == "sqlite":
        for name, default in missing:
            op.execute(f"ALTER TABLE {table} ADD COLUMN {name} TEXT DEFAULT {_quote(default)}")
    else:
        for name, default in missing:
            op.add_column(
                table,
                sa.Column(name, sa.Text(), nullable=True, server_default=default),
            )
    op.execute(
        sa.text(
            f"UPDATE {table} SET "
            "organization_id = COALESCE(organization_id, :org), "
            "workspace_id = COALESCE(workspace_id, :workspace), "
            "user_id = COALESCE(user_id, :user), "
            "updated_at = COALESCE(updated_at, :now)"
        ).bindparams(org=DEFAULT_ORG, workspace=DEFAULT_WORKSPACE, user=DEFAULT_USER, now=now)
    )


def upgrade() -> None:
    for table in _OWNED_TABLES:
        _add_ownership(table)
    existing = _existing_tables()
    for name, columns, indexes in _specs():
        if name in existing:
            continue
        op.create_table(name, *columns)
        for index_name, index_columns in indexes:
            op.create_index(index_name, name, list(index_columns))


def downgrade() -> None:
    existing = _existing_tables()
    for name in reversed(_table_names()):
        if name not in existing:
            continue
        for index_name, _ in next(spec[2] for spec in _specs() if spec[0] == name):
            op.drop_index(index_name, table_name=name)
        op.drop_table(name)
    for table in _OWNED_TABLES:
        existing_columns = {
            str(item["name"]) for item in sa.inspect(op.get_bind()).get_columns(table)
        }
        removable = [
            name
            for name in ("user_id", "workspace_id", "organization_id", "updated_at")
            if name in existing_columns
        ]
        if not removable:
            continue
        if op.get_bind().dialect.name == "sqlite":
            for name in removable:
                op.execute(f"ALTER TABLE {table} DROP COLUMN {name}")
        else:
            for name in removable:
                op.drop_column(table, name)
