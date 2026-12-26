"""Workspace-scoped SQLite repository for projects."""

from __future__ import annotations

import hashlib
import sqlite3
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

PROJECT_STATUSES = {"active", "archived"}


class ProjectError(Exception):
    """Base error for project persistence."""


class ProjectNotFound(ProjectError):
    """Raised when a project does not exist in the caller's workspace."""


class ProjectConflict(ProjectError):
    """Raised when a project conflicts with existing workspace state."""


@dataclass(frozen=True)
class ProjectRecord:
    project_id: str
    name: str
    root_path: str
    workspace_id: str
    description: str
    status: str
    repo_url: str
    default_branch: str
    user_id: str | None
    created_at: str
    updated_at: str

    def as_dict(self) -> dict[str, Any]:
        return {
            "id": self.project_id,
            "name": self.name,
            "root_path": self.root_path,
            "workspace_id": self.workspace_id,
            "description": self.description,
            "status": self.status,
            "repo_url": self.repo_url,
            "default_branch": self.default_branch,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }


def project_id_for(workspace_id: str, root_path: str | Path) -> str:
    digest = hashlib.sha256(f"{workspace_id}::{Path(root_path).resolve()}".encode()).hexdigest()
    return f"proj-{digest[:16]}"


def _now() -> str:
    return datetime.now(UTC).isoformat()


class ProjectStore:
    """SQLite-backed project repository aligned with the migrated projects table."""

    _EXTRA_COLUMNS = {
        "description": "TEXT NOT NULL DEFAULT ''",
        "status": "TEXT NOT NULL DEFAULT 'active'",
        "repo_url": "TEXT NOT NULL DEFAULT ''",
        "default_branch": "TEXT NOT NULL DEFAULT ''",
    }

    def __init__(self, path: str | Path) -> None:
        self.path = str(path)
        if self.path and not self.path.startswith(":"):
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        connection = sqlite3.connect(self.path, timeout=10.0)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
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
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS projects (
                    id TEXT PRIMARY KEY,
                    organization_id TEXT NOT NULL DEFAULT 'org_default',
                    workspace_id TEXT NOT NULL DEFAULT 'workspace_default',
                    user_id TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    name TEXT NOT NULL,
                    root_path TEXT NOT NULL,
                    description TEXT NOT NULL DEFAULT '',
                    status TEXT NOT NULL DEFAULT 'active',
                    repo_url TEXT NOT NULL DEFAULT '',
                    default_branch TEXT NOT NULL DEFAULT ''
                )
                """
            )
            existing = {
                str(row["name"]) for row in conn.execute("PRAGMA table_info(projects)").fetchall()
            }
            for column, definition in self._EXTRA_COLUMNS.items():
                if column not in existing:
                    conn.execute(f"ALTER TABLE projects ADD COLUMN {column} {definition}")
            conn.execute(
                "CREATE INDEX IF NOT EXISTS ix_projects_workspace "
                "ON projects(workspace_id, created_at)"
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS ix_projects_root ON projects(workspace_id, root_path)"
            )

    def _row(self, row: sqlite3.Row) -> ProjectRecord:
        return ProjectRecord(
            project_id=str(row["id"]),
            name=str(row["name"]),
            root_path=str(row["root_path"]),
            workspace_id=str(row["workspace_id"]),
            description=str(row["description"] or ""),
            status=str(row["status"] or "active"),
            repo_url=str(row["repo_url"] or ""),
            default_branch=str(row["default_branch"] or ""),
            user_id=str(row["user_id"]) if row["user_id"] is not None else None,
            created_at=str(row["created_at"]),
            updated_at=str(row["updated_at"]),
        )

    def list_projects(
        self,
        workspace_id: str,
        *,
        include_archived: bool = False,
        limit: int = 200,
    ) -> list[ProjectRecord]:
        capped = max(1, min(int(limit), 500))
        query = "SELECT * FROM projects WHERE workspace_id = ?"
        params: list[Any] = [workspace_id]
        if not include_archived:
            query += " AND status = 'active'"
        query += " ORDER BY created_at DESC, id DESC LIMIT ?"
        params.append(capped)
        with self._connect() as conn:
            rows = conn.execute(query, params).fetchall()
        return [self._row(row) for row in rows]

    def get_project(self, project_id: str, *, workspace_id: str) -> ProjectRecord:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM projects WHERE id = ? AND workspace_id = ?",
                (project_id, workspace_id),
            ).fetchone()
        if row is None:
            raise ProjectNotFound(f"project not found: {project_id}")
        return self._row(row)

    def find_by_root(self, workspace_id: str, root_path: str) -> ProjectRecord | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM projects WHERE workspace_id = ? AND root_path = ?",
                (workspace_id, root_path),
            ).fetchone()
        return self._row(row) if row is not None else None

    def create_project(
        self,
        *,
        workspace_id: str,
        user_id: str | None,
        name: str,
        root_path: str,
        description: str = "",
        repo_url: str = "",
        default_branch: str = "",
        project_id: str | None = None,
    ) -> ProjectRecord:
        cleaned_name = name.strip()
        cleaned_root = root_path.strip()
        if not cleaned_name or len(cleaned_name) > 160:
            raise ProjectError("project name must be between 1 and 160 characters")
        if not cleaned_root:
            raise ProjectError("project root is required")
        identifier = project_id or project_id_for(workspace_id, cleaned_root)
        now = _now()
        with self._connect() as conn:
            existing_root = conn.execute(
                "SELECT id FROM projects WHERE workspace_id = ? AND root_path = ?",
                (workspace_id, cleaned_root),
            ).fetchone()
            if existing_root is not None:
                raise ProjectConflict("a project already exists for this root path")
            existing_id = conn.execute(
                "SELECT id FROM projects WHERE id = ?",
                (identifier,),
            ).fetchone()
            if existing_id is not None:
                identifier = f"proj-{uuid.uuid4().hex[:16]}"
            conn.execute(
                """
                INSERT INTO projects(
                    id, organization_id, workspace_id, user_id, created_at, updated_at,
                    name, root_path, description, status, repo_url, default_branch
                ) VALUES (?, 'org_default', ?, ?, ?, ?, ?, ?, ?, 'active', ?, ?)
                """,
                (
                    identifier,
                    workspace_id,
                    user_id,
                    now,
                    now,
                    cleaned_name,
                    cleaned_root,
                    description.strip(),
                    repo_url.strip(),
                    default_branch.strip(),
                ),
            )
        return self.get_project(identifier, workspace_id=workspace_id)

    def update_project(
        self,
        project_id: str,
        *,
        workspace_id: str,
        name: str | None = None,
        description: str | None = None,
        repo_url: str | None = None,
        default_branch: str | None = None,
    ) -> ProjectRecord:
        updates: list[str] = []
        params: list[Any] = []
        if name is not None:
            cleaned = name.strip()
            if not cleaned or len(cleaned) > 160:
                raise ProjectError("project name must be between 1 and 160 characters")
            updates.append("name = ?")
            params.append(cleaned)
        if description is not None:
            updates.append("description = ?")
            params.append(description.strip())
        if repo_url is not None:
            updates.append("repo_url = ?")
            params.append(repo_url.strip())
        if default_branch is not None:
            updates.append("default_branch = ?")
            params.append(default_branch.strip())
        if not updates:
            raise ProjectError("no project fields to update")
        updates.append("updated_at = ?")
        params.append(_now())
        params.extend([project_id, workspace_id])
        with self._connect() as conn:
            cursor = conn.execute(
                f"UPDATE projects SET {', '.join(updates)} WHERE id = ? AND workspace_id = ?",
                params,
            )
            if cursor.rowcount == 0:
                raise ProjectNotFound(f"project not found: {project_id}")
        return self.get_project(project_id, workspace_id=workspace_id)

    def set_status(self, project_id: str, *, workspace_id: str, status: str) -> ProjectRecord:
        if status not in PROJECT_STATUSES:
            raise ProjectError("project status must be active or archived")
        with self._connect() as conn:
            cursor = conn.execute(
                "UPDATE projects SET status = ?, updated_at = ? WHERE id = ? AND workspace_id = ?",
                (status, _now(), project_id, workspace_id),
            )
            if cursor.rowcount == 0:
                raise ProjectNotFound(f"project not found: {project_id}")
        return self.get_project(project_id, workspace_id=workspace_id)

    def delete_project(self, project_id: str, *, workspace_id: str) -> ProjectRecord:
        record = self.get_project(project_id, workspace_id=workspace_id)
        with self._connect() as conn:
            conn.execute(
                "DELETE FROM projects WHERE id = ? AND workspace_id = ?",
                (project_id, workspace_id),
            )
        return record
