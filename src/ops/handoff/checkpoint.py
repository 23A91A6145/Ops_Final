"""SQLite-backed task checkpoints with patch files and safe restore."""

from __future__ import annotations

import hashlib
import json
import os
import re
import sqlite3
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from ops.data.ownership import ensure_ownership_columns, owner_values


def _safe(value: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9_.-]+", "-", value).strip(".-")
    return cleaned[:120] or "session"


@dataclass(frozen=True)
class Checkpoint:
    checkpoint_id: str
    session_id: str
    run_id: str
    step_index: int
    created_at: str
    state: str
    summary: str
    todos: list[str] = field(default_factory=list)
    files_touched: list[str] = field(default_factory=list)
    patch_path: str | None = None
    patch_sha256: str | None = None
    router: dict[str, Any] = field(default_factory=dict)
    verification: dict[str, Any] = field(default_factory=dict)
    payload: dict[str, Any] = field(default_factory=dict)
    organization_id: str = ""
    workspace_id: str = ""
    user_id: str = ""

    def as_dict(self) -> dict[str, Any]:
        return {
            "checkpoint_id": self.checkpoint_id,
            "session_id": self.session_id,
            "run_id": self.run_id,
            "step_index": self.step_index,
            "created_at": self.created_at,
            "state": self.state,
            "summary": self.summary,
            "todos": list(self.todos),
            "files_touched": list(self.files_touched),
            "patch_path": self.patch_path,
            "patch_sha256": self.patch_sha256,
            "router": dict(self.router),
            "verification": dict(self.verification),
            "payload": dict(self.payload),
            "organization_id": self.organization_id,
            "workspace_id": self.workspace_id,
            "user_id": self.user_id,
        }


class CheckpointStore:
    def __init__(
        self,
        sqlite_path: str | Path,
        directory: str | Path,
        *,
        max_patch_bytes: int = 500_000,
    ) -> None:
        self.sqlite_path = Path(sqlite_path)
        self.sqlite_path.parent.mkdir(parents=True, exist_ok=True)
        self.directory = Path(directory)
        self.directory.mkdir(parents=True, exist_ok=True)
        self.max_patch_bytes = max_patch_bytes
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
                """
            )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_checkpoints_session_step "
                "ON checkpoints(session_id, step_index, created_at)"
            )
            ensure_ownership_columns(connection, "checkpoints")

    def _write_patch(
        self, session_id: str, run_id: str, step_index: int, diff: str
    ) -> tuple[str, str] | None:
        encoded = diff.encode("utf-8")
        if not encoded or len(encoded) > self.max_patch_bytes:
            return None
        directory = self.directory / _safe(session_id)
        directory.mkdir(parents=True, exist_ok=True)
        target = directory / f"{_safe(run_id)}-{step_index:04d}.patch"
        temp = target.with_name(f".{target.name}.{os.getpid()}.{uuid.uuid4().hex}.tmp")
        temp.write_bytes(encoded)
        os.chmod(temp, 0o600)
        os.replace(temp, target)
        digest = hashlib.sha256(encoded).hexdigest()
        return str(target), digest

    def save(
        self,
        *,
        session_id: str,
        run_id: str,
        step_index: int,
        summary: str,
        state: str,
        todos: list[str] | None = None,
        files_touched: list[str] | None = None,
        diff: str | None = None,
        router: dict[str, Any] | None = None,
        verification: dict[str, Any] | None = None,
        payload: dict[str, Any] | None = None,
        user_id: str | None = None,
        workspace_id: str | None = None,
    ) -> Checkpoint:
        checkpoint_id = f"ckpt-{uuid.uuid4().hex}"
        created_at = datetime.now(UTC).isoformat()
        patch = self._write_patch(session_id, run_id, step_index, diff or "")
        patch_path = patch[0] if patch else None
        patch_sha = patch[1] if patch else None
        owner = owner_values(user_id, workspace_id)
        body = dict(payload or {})
        if diff and patch is None:
            body["patch_skipped"] = "diff was empty or exceeded max_patch_bytes"
        checkpoint = Checkpoint(
            checkpoint_id=checkpoint_id,
            session_id=session_id,
            run_id=run_id,
            step_index=step_index,
            created_at=created_at,
            state=state,
            summary=summary[:4000],
            todos=list(todos or [])[:200],
            files_touched=list(files_touched or [])[:500],
            patch_path=patch_path,
            patch_sha256=patch_sha,
            router=dict(router or {}),
            verification=dict(verification or {}),
            payload=body,
            organization_id=str(owner["organization_id"]),
            workspace_id=str(owner["workspace_id"]),
            user_id=str(owner["user_id"]),
        )
        with self._connect() as connection:
            connection.execute(
                "INSERT INTO checkpoints(checkpoint_id, session_id, run_id, step_index, "
                "created_at, state, summary, todos_json, files_json, patch_path, "
                "patch_sha256, router_json, verification_json, payload_json, "
                "organization_id, workspace_id, user_id, updated_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    checkpoint.checkpoint_id,
                    checkpoint.session_id,
                    checkpoint.run_id,
                    checkpoint.step_index,
                    checkpoint.created_at,
                    checkpoint.state,
                    checkpoint.summary,
                    json.dumps(checkpoint.todos, sort_keys=True),
                    json.dumps(checkpoint.files_touched, sort_keys=True),
                    checkpoint.patch_path,
                    checkpoint.patch_sha256,
                    json.dumps(checkpoint.router, sort_keys=True),
                    json.dumps(checkpoint.verification, sort_keys=True),
                    json.dumps(checkpoint.payload, sort_keys=True),
                    owner["organization_id"],
                    owner["workspace_id"],
                    owner["user_id"],
                    owner["updated_at"],
                ),
            )
        return checkpoint

    @staticmethod
    def _row(row: sqlite3.Row) -> Checkpoint:
        return Checkpoint(
            checkpoint_id=str(row["checkpoint_id"]),
            session_id=str(row["session_id"]),
            run_id=str(row["run_id"]),
            step_index=int(row["step_index"]),
            created_at=str(row["created_at"]),
            state=str(row["state"]),
            summary=str(row["summary"]),
            todos=[str(item) for item in json.loads(str(row["todos_json"]))],
            files_touched=[str(item) for item in json.loads(str(row["files_json"]))],
            patch_path=str(row["patch_path"]) if row["patch_path"] else None,
            patch_sha256=str(row["patch_sha256"]) if row["patch_sha256"] else None,
            router=dict(json.loads(str(row["router_json"]))),
            verification=dict(json.loads(str(row["verification_json"]))),
            payload=dict(json.loads(str(row["payload_json"]))),
            organization_id=str(row["organization_id"]),
            workspace_id=str(row["workspace_id"]),
            user_id=str(row["user_id"]),
        )

    def latest(self, session_id: str, *, workspace_id: str | None = None) -> Checkpoint | None:
        clauses = ["session_id = ?"]
        params: list[Any] = [session_id]
        if workspace_id:
            clauses.append("workspace_id = ?")
            params.append(workspace_id)
        with self._connect() as connection:
            row = connection.execute(
                "SELECT * FROM checkpoints WHERE " + " AND ".join(clauses) + " "
                "ORDER BY step_index DESC, created_at DESC LIMIT 1",
                tuple(params),
            ).fetchone()
        return self._row(row) if row else None

    def list(
        self,
        session_id: str | None = None,
        *,
        limit: int = 20,
        workspace_id: str | None = None,
    ) -> list[Checkpoint]:
        clauses: list[str] = []
        params: list[Any] = []
        if session_id:
            clauses.append("session_id = ?")
            params.append(session_id)
        if workspace_id:
            clauses.append("workspace_id = ?")
            params.append(workspace_id)
        where = f" WHERE {' AND '.join(clauses)}" if clauses else ""
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT * FROM checkpoints" + where + " ORDER BY created_at DESC LIMIT ?",
                (*params, max(1, limit)),
            ).fetchall()
        return [self._row(row) for row in rows]

    def patch(self, checkpoint: Checkpoint) -> str:
        if not checkpoint.patch_path:
            return ""
        path = Path(checkpoint.patch_path)
        if not path.exists():
            return ""
        raw = path.read_bytes()
        if checkpoint.patch_sha256 and hashlib.sha256(raw).hexdigest() != checkpoint.patch_sha256:
            raise ValueError("checkpoint patch hash mismatch")
        return raw.decode("utf-8", errors="replace")

    def delete(self, session_id: str) -> int:
        with self._connect() as connection:
            cursor = connection.execute(
                "DELETE FROM checkpoints WHERE session_id = ?", (session_id,)
            )
        directory = self.directory / _safe(session_id)
        if directory.exists():
            for path in directory.glob("*.patch"):
                path.unlink(missing_ok=True)
        return int(cursor.rowcount)
