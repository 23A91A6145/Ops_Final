"""SQLite-backed history for workspace saves and safe rollback."""

from __future__ import annotations

import sqlite3
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class WorkspaceChangeRecord:
    change_id: str
    workspace_id: str
    project_root: str
    path: str
    action: str
    before_exists: bool
    before_sha256: str
    after_sha256: str
    diff: str
    actor_id: str | None
    created_at: str
    rolled_back_at: str | None = None
    rollback_change_id: str | None = None
    before_content: str = ""
    session_id: str = ""
    task_id: str = ""
    run_id: str = ""
    agent_id: str = ""
    approval_id: str = ""
    origin: str = "editor"

    def as_dict(self) -> dict[str, Any]:
        return {
            "change_id": self.change_id,
            "workspace_id": self.workspace_id,
            "project_root": self.project_root,
            "path": self.path,
            "action": self.action,
            "before_exists": self.before_exists,
            "before_sha256": self.before_sha256,
            "after_sha256": self.after_sha256,
            "diff": self.diff,
            "actor_id": self.actor_id,
            "created_at": self.created_at,
            "rolled_back_at": self.rolled_back_at,
            "rollback_change_id": self.rollback_change_id,
            "session_id": self.session_id,
            "task_id": self.task_id,
            "run_id": self.run_id,
            "agent_id": self.agent_id,
            "approval_id": self.approval_id,
            "origin": self.origin,
        }


_HISTORY_COLUMNS: tuple[tuple[str, str], ...] = (
    ("session_id", "TEXT DEFAULT ''"),
    ("task_id", "TEXT DEFAULT ''"),
    ("run_id", "TEXT DEFAULT ''"),
    ("agent_id", "TEXT DEFAULT ''"),
    ("approval_id", "TEXT DEFAULT ''"),
    ("origin", "TEXT DEFAULT 'editor'"),
)


class WorkspaceHistoryStore:
    """Store the pre-change state of saved workspace files for audited rollback."""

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
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS workspace_changes (
                    change_id TEXT PRIMARY KEY,
                    workspace_id TEXT NOT NULL,
                    project_root TEXT NOT NULL,
                    path TEXT NOT NULL,
                    action TEXT NOT NULL,
                    before_exists INTEGER NOT NULL,
                    before_content TEXT NOT NULL,
                    before_sha256 TEXT NOT NULL,
                    after_sha256 TEXT NOT NULL,
                    diff TEXT NOT NULL,
                    actor_id TEXT,
                    created_at TEXT NOT NULL,
                    rolled_back_at TEXT,
                    rollback_change_id TEXT
                )
                """
            )
            existing = {
                str(row[1])
                for row in connection.execute("PRAGMA table_info(workspace_changes)").fetchall()
            }
            for name, kind in _HISTORY_COLUMNS:
                if name not in existing:
                    connection.execute(f"ALTER TABLE workspace_changes ADD COLUMN {name} {kind}")
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_workspace_changes_scope "
                "ON workspace_changes(workspace_id, project_root, created_at)"
            )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_workspace_changes_session "
                "ON workspace_changes(workspace_id, session_id, created_at)"
            )
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS workspace_approval_consumptions (
                    approval_id TEXT PRIMARY KEY,
                    workspace_id TEXT NOT NULL,
                    consumed_at TEXT NOT NULL,
                    result_json TEXT NOT NULL
                )
                """
            )

    @staticmethod
    def _row(row: sqlite3.Row) -> WorkspaceChangeRecord:
        return WorkspaceChangeRecord(
            change_id=str(row["change_id"]),
            workspace_id=str(row["workspace_id"]),
            project_root=str(row["project_root"]),
            path=str(row["path"]),
            action=str(row["action"]),
            before_exists=bool(row["before_exists"]),
            before_sha256=str(row["before_sha256"] or ""),
            after_sha256=str(row["after_sha256"] or ""),
            diff=str(row["diff"] or ""),
            actor_id=str(row["actor_id"]) if row["actor_id"] else None,
            created_at=str(row["created_at"]),
            rolled_back_at=str(row["rolled_back_at"]) if row["rolled_back_at"] else None,
            rollback_change_id=(
                str(row["rollback_change_id"]) if row["rollback_change_id"] else None
            ),
            before_content=str(row["before_content"] or ""),
            session_id=str(row["session_id"] or ""),
            task_id=str(row["task_id"] or ""),
            run_id=str(row["run_id"] or ""),
            agent_id=str(row["agent_id"] or ""),
            approval_id=str(row["approval_id"] or ""),
            origin=str(row["origin"] or "editor"),
        )

    def record(
        self,
        *,
        workspace_id: str,
        project_root: str,
        path: str,
        action: str,
        before_exists: bool,
        before_content: str,
        before_sha256: str,
        after_sha256: str,
        diff: str,
        actor_id: str | None,
        session_id: str | None = None,
        task_id: str | None = None,
        run_id: str | None = None,
        agent_id: str | None = None,
        approval_id: str | None = None,
        origin: str = "editor",
    ) -> WorkspaceChangeRecord:
        change_id = f"wchg-{uuid.uuid4().hex[:16]}"
        created_at = datetime.now(UTC).isoformat()
        with self._connect() as connection:
            connection.execute(
                "INSERT INTO workspace_changes(change_id, workspace_id, project_root, path, "
                "action, before_exists, before_content, before_sha256, after_sha256, diff, "
                "actor_id, created_at, session_id, task_id, run_id, agent_id, approval_id, origin) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    change_id,
                    workspace_id,
                    project_root,
                    path,
                    action,
                    int(before_exists),
                    before_content,
                    before_sha256,
                    after_sha256,
                    diff,
                    actor_id,
                    created_at,
                    session_id or "",
                    task_id or "",
                    run_id or "",
                    agent_id or "",
                    approval_id or "",
                    origin,
                ),
            )
        return WorkspaceChangeRecord(
            change_id=change_id,
            workspace_id=workspace_id,
            project_root=project_root,
            path=path,
            action=action,
            before_exists=before_exists,
            before_sha256=before_sha256,
            after_sha256=after_sha256,
            diff=diff,
            actor_id=actor_id,
            created_at=created_at,
            before_content=before_content,
            session_id=session_id or "",
            task_id=task_id or "",
            run_id=run_id or "",
            agent_id=agent_id or "",
            approval_id=approval_id or "",
            origin=origin,
        )

    def get(
        self,
        change_id: str,
        *,
        workspace_id: str,
        project_root: str | None = None,
    ) -> WorkspaceChangeRecord | None:
        clauses = ["change_id = ?", "workspace_id = ?"]
        params: list[Any] = [change_id, workspace_id]
        if project_root is not None:
            clauses.append("project_root = ?")
            params.append(project_root)
        with self._connect() as connection:
            row = connection.execute(
                "SELECT * FROM workspace_changes WHERE " + " AND ".join(clauses),
                tuple(params),
            ).fetchone()
        return self._row(row) if row else None

    @staticmethod
    def _filters(
        *,
        workspace_id: str | None,
        project_root: str | None,
        session_id: str | None,
        task_id: str | None,
        path: str | None,
        origin: str | None,
    ) -> tuple[str, list[Any]]:
        clauses: list[str] = []
        params: list[Any] = []
        if workspace_id is not None:
            clauses.append("workspace_id = ?")
            params.append(workspace_id)
        if project_root is not None:
            clauses.append("project_root = ?")
            params.append(project_root)
        if session_id:
            clauses.append("session_id = ?")
            params.append(session_id)
        if task_id:
            clauses.append("task_id = ?")
            params.append(task_id)
        if path:
            clauses.append("path = ?")
            params.append(path)
        if origin:
            clauses.append("origin = ?")
            params.append(origin)
        where = f" WHERE {' AND '.join(clauses)}" if clauses else ""
        return where, params

    def count(
        self,
        *,
        workspace_id: str | None = None,
        project_root: str | None = None,
        session_id: str | None = None,
        task_id: str | None = None,
        path: str | None = None,
        origin: str | None = None,
    ) -> int:
        where, params = self._filters(
            workspace_id=workspace_id,
            project_root=project_root,
            session_id=session_id,
            task_id=task_id,
            path=path,
            origin=origin,
        )
        with self._connect() as connection:
            row = connection.execute(
                "SELECT COUNT(*) FROM workspace_changes" + where, tuple(params)
            ).fetchone()
        return int(row[0]) if row else 0

    def list(
        self,
        *,
        workspace_id: str,
        project_root: str | None = None,
        session_id: str | None = None,
        task_id: str | None = None,
        path: str | None = None,
        origin: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> list[WorkspaceChangeRecord]:
        where, params = self._filters(
            workspace_id=workspace_id,
            project_root=project_root,
            session_id=session_id,
            task_id=task_id,
            path=path,
            origin=origin,
        )
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT * FROM workspace_changes"
                + where
                + " ORDER BY created_at DESC, change_id DESC LIMIT ? OFFSET ?",
                (*params, max(1, min(int(limit), 200)), max(0, int(offset))),
            ).fetchall()
        return [self._row(row) for row in rows]

    def mark_rolled_back(self, change_id: str, rollback_change_id: str) -> None:
        with self._connect() as connection:
            connection.execute(
                "UPDATE workspace_changes SET rolled_back_at = ?, rollback_change_id = ? "
                "WHERE change_id = ? AND rolled_back_at IS NULL",
                (datetime.now(UTC).isoformat(), rollback_change_id, change_id),
            )

    def consume_approval(
        self,
        approval_id: str,
        *,
        workspace_id: str,
        result: dict[str, Any],
    ) -> bool:
        import json

        try:
            with self._connect() as connection:
                connection.execute(
                    "INSERT INTO workspace_approval_consumptions("
                    "approval_id, workspace_id, consumed_at, result_json) VALUES (?, ?, ?, ?)",
                    (
                        approval_id,
                        workspace_id,
                        datetime.now(UTC).isoformat(),
                        json.dumps(result, sort_keys=True),
                    ),
                )
        except sqlite3.IntegrityError:
            return False
        return True
