"""SQLite-backed per-user, per-project memory with explicit trust labels."""

from __future__ import annotations

import json
import re
import sqlite3
import time
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ops.memory.files import redact_secrets

ALLOWED_KINDS = ("fact", "preference", "decision", "note", "procedure")
ALLOWED_SOURCES = ("user", "repo", "upload", "tool_output", "automation", "untrusted")
TAG_RE = re.compile(r"[^a-zA-Z0-9_.:-]+")


class ProjectMemoryError(ValueError):
    pass


def normalize_project_root(root: str | Path) -> str:
    try:
        return str(Path(root).expanduser().resolve())
    except OSError as exc:
        raise ProjectMemoryError(f"invalid project root: {root}") from exc


@dataclass(frozen=True)
class ProjectMemoryEntry:
    entry_id: str
    workspace_id: str
    user_id: str
    project_root: str
    kind: str
    content: str
    source: str
    trusted: bool
    tags: tuple[str, ...]
    created_at: str
    updated_at: str

    def as_dict(self) -> dict[str, Any]:
        return {
            "entry_id": self.entry_id,
            "workspace_id": self.workspace_id,
            "user_id": self.user_id,
            "project_root": self.project_root,
            "kind": self.kind,
            "content": self.content,
            "source": self.source,
            "trusted": self.trusted,
            "tags": list(self.tags),
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }


class ProjectMemoryStore:
    def __init__(
        self,
        path: str | Path,
        *,
        max_items: int = 50,
        max_content_chars: int = 8000,
    ) -> None:
        self.path = Path(path)
        self.max_items = max(1, max_items)
        self.max_content_chars = max(64, max_content_chars)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.connection = sqlite3.connect(self.path, timeout=5.0)
        self.connection.row_factory = sqlite3.Row
        self._init()

    def _init(self) -> None:
        self.connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS project_memories (
                entry_id TEXT PRIMARY KEY,
                workspace_id TEXT NOT NULL,
                user_id TEXT NOT NULL,
                project_root TEXT NOT NULL,
                kind TEXT NOT NULL,
                content TEXT NOT NULL,
                source TEXT NOT NULL,
                trusted INTEGER NOT NULL,
                tags_json TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS project_memories_scope_idx
            ON project_memories(workspace_id, user_id, project_root, created_at DESC);
            """
        )
        self.connection.commit()

    def _scope(
        self,
        workspace_id: str,
        user_id: str,
        project_root: str | Path,
    ) -> tuple[str, str, str]:
        workspace = str(workspace_id or "").strip()
        user = str(user_id or "").strip()
        if not workspace or not user:
            raise ProjectMemoryError("workspace and user scope are required")
        return workspace, user, normalize_project_root(project_root)

    def _row(self, row: sqlite3.Row) -> ProjectMemoryEntry:
        tags = json.loads(str(row["tags_json"] or "[]"))
        return ProjectMemoryEntry(
            entry_id=str(row["entry_id"]),
            workspace_id=str(row["workspace_id"]),
            user_id=str(row["user_id"]),
            project_root=str(row["project_root"]),
            kind=str(row["kind"]),
            content=str(row["content"]),
            source=str(row["source"]),
            trusted=bool(row["trusted"]),
            tags=tuple(str(tag) for tag in tags if isinstance(tag, str)),
            created_at=str(row["created_at"]),
            updated_at=str(row["updated_at"]),
        )

    @staticmethod
    def _clean_tags(tags: list[str] | tuple[str, ...] | None) -> tuple[str, ...]:
        cleaned: list[str] = []
        for raw in list(tags or [])[:20]:
            tag = TAG_RE.sub("-", str(raw).strip()).strip("-")[:40]
            if tag and tag not in cleaned:
                cleaned.append(tag)
        return tuple(cleaned)

    def add(
        self,
        *,
        workspace_id: str,
        user_id: str,
        project_root: str | Path,
        content: str,
        kind: str = "note",
        source: str = "user",
        tags: list[str] | tuple[str, ...] | None = None,
    ) -> ProjectMemoryEntry:
        workspace, user, root = self._scope(workspace_id, user_id, project_root)
        normalized_kind = str(kind or "note").strip().lower()
        if normalized_kind not in ALLOWED_KINDS:
            raise ProjectMemoryError(
                "memory kind must be fact, preference, decision, note, or procedure; "
                "policy is not allowed"
            )
        normalized_source = str(source or "user").strip().lower()
        if normalized_source not in ALLOWED_SOURCES:
            raise ProjectMemoryError("unknown memory source")
        text = redact_secrets(str(content or "")).strip()
        if not text:
            raise ProjectMemoryError("memory content is empty")
        if len(text) > self.max_content_chars:
            raise ProjectMemoryError(f"memory content exceeds {self.max_content_chars} characters")
        now = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        entry_id = f"mem-{uuid.uuid4().hex[:16]}"
        clean_tags = self._clean_tags(tags)
        trusted = normalized_source == "user"
        with self.connection:
            self.connection.execute(
                "INSERT INTO project_memories(entry_id, workspace_id, user_id, project_root, "
                "kind, content, source, trusted, tags_json, created_at, updated_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    entry_id,
                    workspace,
                    user,
                    root,
                    normalized_kind,
                    text,
                    normalized_source,
                    int(trusted),
                    json.dumps(list(clean_tags)),
                    now,
                    now,
                ),
            )
            self.connection.execute(
                "DELETE FROM project_memories WHERE rowid IN ("
                "SELECT rowid FROM project_memories "
                "WHERE workspace_id = ? AND user_id = ? AND project_root = ? "
                "ORDER BY created_at DESC, rowid DESC LIMIT -1 OFFSET ?"
                ")",
                (workspace, user, root, self.max_items),
            )
        return ProjectMemoryEntry(
            entry_id=entry_id,
            workspace_id=workspace,
            user_id=user,
            project_root=root,
            kind=normalized_kind,
            content=text,
            source=normalized_source,
            trusted=trusted,
            tags=clean_tags,
            created_at=now,
            updated_at=now,
        )

    def list_all_entries(
        self,
        *,
        workspace_id: str,
        user_id: str,
        limit: int = 5000,
    ) -> list[ProjectMemoryEntry]:
        workspace = str(workspace_id or "").strip()
        user = str(user_id or "").strip()
        if not workspace or not user:
            raise ProjectMemoryError("workspace and user scope are required")
        count = max(1, min(20_000, int(limit)))
        rows = self.connection.execute(
            "SELECT * FROM project_memories "
            "WHERE workspace_id = ? AND user_id = ? "
            "ORDER BY created_at DESC, rowid DESC LIMIT ?",
            (workspace, user, count),
        ).fetchall()
        return [self._row(row) for row in rows]

    def list_entries(
        self,
        *,
        workspace_id: str,
        user_id: str,
        project_root: str | Path,
        limit: int | None = None,
    ) -> list[ProjectMemoryEntry]:
        workspace, user, root = self._scope(workspace_id, user_id, project_root)
        count = self.max_items if limit is None else max(1, min(self.max_items, int(limit)))
        rows = self.connection.execute(
            "SELECT * FROM project_memories "
            "WHERE workspace_id = ? AND user_id = ? AND project_root = ? "
            "ORDER BY created_at DESC, rowid DESC LIMIT ?",
            (workspace, user, root, count),
        ).fetchall()
        return [self._row(row) for row in rows]

    def search(
        self,
        query: str,
        *,
        workspace_id: str,
        user_id: str,
        project_root: str | Path,
        limit: int = 8,
    ) -> list[ProjectMemoryEntry]:
        entries = self.list_entries(
            workspace_id=workspace_id,
            user_id=user_id,
            project_root=project_root,
        )
        tokens = {token for token in re.findall(r"[a-z0-9_]+", query.lower()) if len(token) > 1}
        if not tokens:
            return entries[: max(0, limit)]

        scored: list[tuple[int, int, ProjectMemoryEntry]] = []
        for index, entry in enumerate(entries):
            haystack = f"{entry.kind} {entry.content} {' '.join(entry.tags)}".lower()
            score = sum(1 for token in tokens if token in haystack)
            if score:
                scored.append((score, -index, entry))
        scored.sort(key=lambda item: (item[0], item[1]), reverse=True)
        return [item[2] for item in scored[: max(0, limit)]]

    def get(
        self,
        entry_id: str,
        *,
        workspace_id: str,
        user_id: str,
        project_root: str | Path,
    ) -> ProjectMemoryEntry | None:
        workspace, user, root = self._scope(workspace_id, user_id, project_root)
        row = self.connection.execute(
            "SELECT * FROM project_memories WHERE entry_id = ? AND workspace_id = ? "
            "AND user_id = ? AND project_root = ?",
            (entry_id, workspace, user, root),
        ).fetchone()
        return self._row(row) if row is not None else None

    def delete(
        self,
        entry_id: str,
        *,
        workspace_id: str,
        user_id: str,
        project_root: str | Path,
    ) -> bool:
        workspace, user, root = self._scope(workspace_id, user_id, project_root)
        with self.connection:
            cursor = self.connection.execute(
                "DELETE FROM project_memories WHERE entry_id = ? AND workspace_id = ? "
                "AND user_id = ? AND project_root = ?",
                (entry_id, workspace, user, root),
            )
        return cursor.rowcount > 0

    def clear(
        self,
        *,
        workspace_id: str,
        user_id: str,
        project_root: str | Path,
    ) -> int:
        workspace, user, root = self._scope(workspace_id, user_id, project_root)
        with self.connection:
            cursor = self.connection.execute(
                "DELETE FROM project_memories WHERE workspace_id = ? AND user_id = ? "
                "AND project_root = ?",
                (workspace, user, root),
            )
        return int(cursor.rowcount)

    def stats(
        self,
        *,
        workspace_id: str,
        user_id: str,
        project_root: str | Path,
    ) -> dict[str, Any]:
        entries = self.list_entries(
            workspace_id=workspace_id,
            user_id=user_id,
            project_root=project_root,
        )
        return {
            "entries": len(entries),
            "trusted": sum(1 for entry in entries if entry.trusted),
            "untrusted": sum(1 for entry in entries if not entry.trusted),
            "max_items": self.max_items,
        }

    def close(self) -> None:
        self.connection.close()

    def __del__(self) -> None:
        try:
            self.close()
        except Exception:
            pass
