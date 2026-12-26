"""Shared ownership defaults and additive schema helpers."""

from __future__ import annotations

import sqlite3
from datetime import UTC, datetime
from typing import Any

DEFAULT_ORGANIZATION_ID = "org_default"
DEFAULT_WORKSPACE_ID = "workspace_default"
DEFAULT_USER_ID = "system"
OWNERSHIP_COLUMNS = ("organization_id", "workspace_id", "user_id", "updated_at")


def _quote(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def ensure_ownership_columns(connection: sqlite3.Connection, table: str) -> None:
    """Add P06 ownership columns to a legacy table without rewriting its rows."""

    existing = {str(row[1]) for row in connection.execute(f"PRAGMA table_info({table})")}
    now = datetime.now(UTC).isoformat()
    defaults: dict[str, str] = {
        "organization_id": DEFAULT_ORGANIZATION_ID,
        "workspace_id": DEFAULT_WORKSPACE_ID,
        "user_id": DEFAULT_USER_ID,
        "updated_at": now,
    }
    for column in OWNERSHIP_COLUMNS:
        if column in existing:
            continue
        connection.execute(
            f"ALTER TABLE {table} ADD COLUMN {column} TEXT DEFAULT {_quote(defaults[column])}"
        )
    assignments = ", ".join(f"{column} = COALESCE({column}, ?)" for column in OWNERSHIP_COLUMNS)
    connection.execute(
        f"UPDATE {table} SET {assignments}",
        tuple(defaults[column] for column in OWNERSHIP_COLUMNS),
    )


def owner_values(user_id: str | None, workspace_id: str | None) -> dict[str, Any]:
    return {
        "organization_id": DEFAULT_ORGANIZATION_ID,
        "workspace_id": workspace_id or DEFAULT_WORKSPACE_ID,
        "user_id": user_id or DEFAULT_USER_ID,
        "updated_at": datetime.now(UTC).isoformat(),
    }
