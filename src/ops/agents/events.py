"""Persistent, workspace-scoped agent trace events."""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from ops.agents.base import AgentEvent
from ops.data.ownership import owner_values
from ops.diagnostics import redact

MAX_MESSAGE_CHARS = 2000
MAX_DATA_CHARS = 20_000
DEFAULT_LIMIT = 200


class AgentEventStore:
    """SQLite-backed event history with workspace isolation and redaction."""

    def __init__(self, sqlite_path: str | Path) -> None:
        self.sqlite_path = Path(sqlite_path)
        self.sqlite_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        connection = sqlite3.connect(self.sqlite_path, timeout=5.0)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA busy_timeout=5000")
        try:
            yield connection
            connection.commit()
        finally:
            connection.close()

    def _init_db(self) -> None:
        with self._connect() as connection:
            connection.execute("PRAGMA journal_mode=WAL")
            connection.execute("PRAGMA synchronous=NORMAL")
            connection.execute(
                "CREATE TABLE IF NOT EXISTS agent_events ("
                "id INTEGER PRIMARY KEY AUTOINCREMENT, "
                "organization_id TEXT, workspace_id TEXT, user_id TEXT, "
                "session_id TEXT, step_index INTEGER DEFAULT -1, "
                "kind TEXT, agent TEXT, message TEXT DEFAULT '', "
                "data_json TEXT DEFAULT '{}', created_at TEXT)"
            )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_agent_events_session "
                "ON agent_events(session_id, id)"
            )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_agent_events_workspace "
                "ON agent_events(workspace_id, id)"
            )

    def record(
        self,
        event: AgentEvent,
        *,
        workspace_id: str | None = None,
        user_id: str | None = None,
    ) -> None:
        owner = owner_values(user_id, workspace_id)
        message = redact(str(event.message))[:MAX_MESSAGE_CHARS]
        try:
            encoded = json.dumps(redact(dict(event.data)), sort_keys=True, default=str)[
                :MAX_DATA_CHARS
            ]
        except (TypeError, ValueError):
            encoded = "{}"
        now = datetime.now(UTC).isoformat()
        with self._connect() as connection:
            connection.execute(
                "INSERT INTO agent_events(organization_id, workspace_id, user_id, session_id, "
                "step_index, kind, agent, message, data_json, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    str(owner["organization_id"]),
                    str(owner["workspace_id"]),
                    str(owner["user_id"]),
                    str(event.session_id)[:200],
                    int(event.step_index),
                    str(event.kind)[:120],
                    str(event.agent)[:120],
                    message,
                    encoded,
                    now,
                ),
            )

    def list(
        self,
        *,
        session_id: str | None = None,
        workspace_id: str | None = None,
        limit: int = DEFAULT_LIMIT,
    ) -> list[dict[str, Any]]:
        clauses: list[str] = []
        params: list[Any] = []
        if session_id is not None:
            clauses.append("session_id = ?")
            params.append(session_id)
        if workspace_id is not None:
            clauses.append("workspace_id = ?")
            params.append(workspace_id)
        where = f" WHERE {' AND '.join(clauses)}" if clauses else ""
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT * FROM agent_events" + where + " ORDER BY id DESC LIMIT ?",
                (*params, max(1, min(1000, int(limit)))),
            ).fetchall()
        events: list[dict[str, Any]] = []
        for row in reversed(rows):
            try:
                data = dict(json.loads(str(row["data_json"] or "{}")))
            except (TypeError, ValueError):
                data = {}
            events.append(
                {
                    "kind": str(row["kind"] or ""),
                    "agent": str(row["agent"] or ""),
                    "session_id": str(row["session_id"] or ""),
                    "step_index": int(row["step_index"] if row["step_index"] is not None else -1),
                    "message": str(row["message"] or ""),
                    "data": data,
                }
            )
        return events

    def list_since(
        self,
        *,
        after_id: int = 0,
        session_id: str | None = None,
        workspace_id: str | None = None,
        limit: int = 500,
    ) -> list[dict[str, Any]]:
        """Return persisted events with a monotonic id greater than after_id (oldest first)."""
        clauses = ["id > ?"]
        params: list[Any] = [max(0, int(after_id))]
        if session_id:
            clauses.append("session_id = ?")
            params.append(session_id)
        if workspace_id is not None:
            clauses.append("workspace_id = ?")
            params.append(workspace_id)
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT * FROM agent_events WHERE "
                + " AND ".join(clauses)
                + " ORDER BY id ASC LIMIT ?",
                (*params, max(1, min(2000, int(limit)))),
            ).fetchall()
        events: list[dict[str, Any]] = []
        for row in rows:
            try:
                data = dict(json.loads(str(row["data_json"] or "{}")))
            except (TypeError, ValueError):
                data = {}
            events.append(
                {
                    "id": int(row["id"]),
                    "kind": str(row["kind"] or ""),
                    "agent": str(row["agent"] or ""),
                    "session_id": str(row["session_id"] or ""),
                    "step_index": int(row["step_index"] if row["step_index"] is not None else -1),
                    "message": str(row["message"] or ""),
                    "data": data,
                    "created_at": str(row["created_at"] or ""),
                }
            )
        return events
