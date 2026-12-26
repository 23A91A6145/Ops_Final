from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

_MAX_ACTIONS = 1000


class StudioStore:
    """SQLite persistence for workspace-scoped Studio controls and actions."""

    def __init__(self, path: str | Path) -> None:
        self.path = str(path)
        if self.path and not self.path.startswith(":"):
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        connection = sqlite3.connect(self.path, timeout=10.0)
        connection.row_factory = sqlite3.Row
        try:
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS studio_controls (
                    workspace_id TEXT NOT NULL,
                    session_id TEXT NOT NULL,
                    control_json TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    PRIMARY KEY (workspace_id, session_id)
                );
                CREATE TABLE IF NOT EXISTS studio_actions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    workspace_id TEXT,
                    session_id TEXT,
                    action TEXT NOT NULL,
                    at TEXT NOT NULL,
                    event_json TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_studio_actions_workspace
                    ON studio_actions (workspace_id, id);
                """
            )

    def load_controls(self) -> dict[tuple[str, str], dict[str, Any]]:
        controls: dict[tuple[str, str], dict[str, Any]] = {}
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT workspace_id, session_id, control_json FROM studio_controls"
            ).fetchall()
        for row in rows:
            try:
                value = json.loads(row["control_json"])
            except (TypeError, ValueError):
                continue
            if isinstance(value, dict) and value:
                controls[(str(row["workspace_id"]), str(row["session_id"]))] = value
        return controls

    def save_control(
        self,
        workspace_id: str,
        session_id: str,
        control: dict[str, Any],
    ) -> None:
        with self._connect() as conn:
            if not control:
                conn.execute(
                    "DELETE FROM studio_controls WHERE workspace_id = ? AND session_id = ?",
                    (workspace_id, session_id),
                )
                return
            conn.execute(
                """
                INSERT INTO studio_controls
                    (workspace_id, session_id, control_json, updated_at)
                VALUES (?, ?, ?, ?)
                ON CONFLICT (workspace_id, session_id) DO UPDATE SET
                    control_json = excluded.control_json,
                    updated_at = excluded.updated_at
                """,
                (
                    workspace_id,
                    session_id,
                    json.dumps(control, sort_keys=True, separators=(",", ":")),
                    datetime.now(UTC).isoformat(),
                ),
            )

    def load_actions(self) -> list[dict[str, Any]]:
        actions: list[dict[str, Any]] = []
        with self._connect() as conn:
            rows = conn.execute("SELECT event_json FROM studio_actions ORDER BY id ASC").fetchall()
        for row in rows:
            try:
                event = json.loads(row["event_json"])
            except (TypeError, ValueError):
                continue
            if isinstance(event, dict):
                actions.append(event)
        return actions

    def record_action(self, event: dict[str, Any]) -> None:
        workspace_id = event.get("workspace_id")
        at = str(event.get("at") or datetime.now(UTC).isoformat())
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO studio_actions
                    (workspace_id, session_id, action, at, event_json)
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    str(workspace_id) if workspace_id is not None else None,
                    str(event.get("session_id") or ""),
                    str(event.get("action") or ""),
                    at,
                    json.dumps(event, sort_keys=True, separators=(",", ":")),
                ),
            )
            conn.execute(
                """
                DELETE FROM studio_actions
                WHERE id NOT IN (
                    SELECT id FROM studio_actions ORDER BY id DESC LIMIT ?
                )
                """,
                (_MAX_ACTIONS,),
            )
