"""Persistent approval records for high-risk agent changes."""

from __future__ import annotations

import json
import sqlite3
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from ops.data.ownership import (
    DEFAULT_ORGANIZATION_ID,
    DEFAULT_USER_ID,
    DEFAULT_WORKSPACE_ID,
    owner_values,
)

APPROVAL_STATES = ("pending", "approved", "rejected")
_DECISIONS = {
    "approve": "approved",
    "approved": "approved",
    "reject": "rejected",
    "rejected": "rejected",
}
_TIMESTAMP_DEFAULT = "1970-01-01T00:00:00+00:00"

_TABLE_COLUMNS: list[tuple[str, str]] = [
    ("id", "TEXT PRIMARY KEY"),
    ("organization_id", "TEXT"),
    ("workspace_id", "TEXT"),
    ("user_id", "TEXT"),
    ("run_id", "TEXT"),
    ("agent_run_id", "TEXT"),
    ("session_id", "TEXT"),
    ("step_index", "INTEGER DEFAULT -1"),
    ("kind", "TEXT"),
    ("state", "TEXT DEFAULT 'pending'"),
    ("risk", "TEXT DEFAULT 'high'"),
    ("summary", "TEXT DEFAULT ''"),
    ("diff", "TEXT DEFAULT ''"),
    ("diff_sha256", "TEXT DEFAULT ''"),
    ("payload_json", "TEXT DEFAULT '{}'"),
    ("requested_by", "TEXT"),
    ("decided_by", "TEXT"),
    ("decided_at", "TEXT"),
    ("reason", "TEXT DEFAULT ''"),
    ("created_at", "TEXT"),
    ("updated_at", "TEXT"),
]


class ApprovalError(ValueError):
    """Invalid approval operation."""


class ApprovalConflict(ApprovalError):
    """Approval was already decided."""


class ApprovalNotFound(KeyError):
    """Approval record does not exist in the requested scope."""


@dataclass(frozen=True)
class ApprovalRecord:
    approval_id: str
    session_id: str
    run_id: str
    step_index: int
    action: str
    state: str
    risk: str
    summary: str
    diff: str
    diff_sha256: str
    payload: dict[str, Any] = field(default_factory=dict)
    requested_at: str = ""
    decided_at: str | None = None
    decided_by: str | None = None
    requested_by: str | None = None
    note: str = ""
    organization_id: str = DEFAULT_ORGANIZATION_ID
    workspace_id: str = DEFAULT_WORKSPACE_ID
    user_id: str = DEFAULT_USER_ID

    @property
    def files(self) -> list[str]:
        raw = self.payload.get("actions", [])
        paths: list[str] = []
        for item in raw if isinstance(raw, list) else []:
            if isinstance(item, dict) and item.get("path"):
                path = str(item["path"])
                if path not in paths:
                    paths.append(path)
        return paths

    def as_dict(self) -> dict[str, Any]:
        return {
            "id": self.approval_id,
            "approval_id": self.approval_id,
            "session_id": self.session_id,
            "run_id": self.run_id,
            "step_index": self.step_index,
            "action": self.action,
            "state": self.state,
            "risk": self.risk,
            "summary": self.summary,
            "diff": self.diff,
            "diff_sha256": self.diff_sha256,
            "files": self.files,
            "payload": dict(self.payload),
            "requested_at": self.requested_at,
            "created_at": self.requested_at,
            "at": self.requested_at,
            "decided_at": self.decided_at,
            "decided_by": self.decided_by,
            "requested_by": self.requested_by,
            "note": self.note,
            "reason": self.note,
            "organization_id": self.organization_id,
            "workspace_id": self.workspace_id,
            "user_id": self.user_id,
        }


class ApprovalStore:
    """SQLite-backed approval records scoped by workspace and session."""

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
            existing = {
                str(row[1]) for row in connection.execute("PRAGMA table_info(approvals)").fetchall()
            }
            if not existing:
                columns = ", ".join(f"{name} {kind}" for name, kind in _TABLE_COLUMNS)
                connection.execute(f"CREATE TABLE approvals ({columns})")
            else:
                defaults = {
                    "organization_id": DEFAULT_ORGANIZATION_ID,
                    "workspace_id": DEFAULT_WORKSPACE_ID,
                    "user_id": DEFAULT_USER_ID,
                    "agent_run_id": "''",
                    "session_id": "''",
                    "step_index": "-1",
                    "kind": "'agent_patch'",
                    "state": "'pending'",
                    "risk": "'high'",
                    "summary": "''",
                    "diff": "''",
                    "diff_sha256": "''",
                    "payload_json": "'{}'",
                    "requested_by": "NULL",
                    "decided_by": "NULL",
                    "decided_at": "NULL",
                    "reason": "''",
                    "created_at": f"'{_TIMESTAMP_DEFAULT}'",
                    "updated_at": f"'{_TIMESTAMP_DEFAULT}'",
                }
                for name, kind in _TABLE_COLUMNS:
                    if name in existing or name == "id":
                        continue
                    connection.execute(
                        f"ALTER TABLE approvals ADD COLUMN {name} {kind.split(' DEFAULT ')[0]} "
                        f"DEFAULT {defaults[name]}"
                    )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_approvals_session "
                "ON approvals(session_id, created_at)"
            )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_approvals_workspace_state "
                "ON approvals(workspace_id, state, created_at)"
            )

    @staticmethod
    def _row(row: sqlite3.Row) -> ApprovalRecord:
        payload_raw = row["payload_json"]
        try:
            payload = dict(json.loads(str(payload_raw or "{}")))
        except (TypeError, ValueError):
            payload = {}
        return ApprovalRecord(
            approval_id=str(row["id"]),
            session_id=str(row["session_id"] or ""),
            run_id=str(row["agent_run_id"] or ""),
            step_index=int(row["step_index"] if row["step_index"] is not None else -1),
            action=str(row["kind"] or ""),
            state=str(row["state"] or "pending"),
            risk=str(row["risk"] or "high"),
            summary=str(row["summary"] or ""),
            diff=str(row["diff"] or ""),
            diff_sha256=str(row["diff_sha256"] or ""),
            payload=payload,
            requested_at=str(row["created_at"] or ""),
            decided_at=str(row["decided_at"]) if row["decided_at"] else None,
            decided_by=str(row["decided_by"]) if row["decided_by"] else None,
            requested_by=str(row["requested_by"]) if row["requested_by"] else None,
            note=str(row["reason"] or ""),
            organization_id=str(row["organization_id"] or DEFAULT_ORGANIZATION_ID),
            workspace_id=str(row["workspace_id"] or DEFAULT_WORKSPACE_ID),
            user_id=str(row["user_id"] or DEFAULT_USER_ID),
        )

    def create(
        self,
        *,
        session_id: str,
        run_id: str,
        step_index: int,
        action: str,
        risk: str,
        summary: str,
        diff: str,
        payload: dict[str, Any] | None = None,
        user_id: str | None = None,
        workspace_id: str | None = None,
        requested_by: str | None = None,
    ) -> ApprovalRecord:
        import hashlib

        approval_id = f"appr-{uuid.uuid4().hex[:16]}"
        now = datetime.now(UTC).isoformat()
        owner = owner_values(user_id, workspace_id)
        body = dict(payload or {})
        encoded_payload = json.dumps(body, sort_keys=True)
        diff_text = str(diff or "")
        digest = hashlib.sha256(diff_text.encode("utf-8")).hexdigest()
        with self._connect() as connection:
            connection.execute(
                "INSERT INTO approvals(id, organization_id, workspace_id, user_id, run_id, "
                "agent_run_id, session_id, step_index, kind, state, risk, summary, diff, "
                "diff_sha256, payload_json, requested_by, reason, created_at, updated_at) "
                "VALUES (?, ?, ?, ?, NULL, ?, ?, ?, ?, 'pending', ?, ?, ?, ?, ?, ?, '', ?, ?)",
                (
                    approval_id,
                    owner["organization_id"],
                    owner["workspace_id"],
                    owner["user_id"],
                    run_id,
                    session_id,
                    int(step_index),
                    str(action),
                    str(risk),
                    str(summary)[:2000],
                    diff_text,
                    digest,
                    encoded_payload,
                    requested_by or owner["user_id"],
                    now,
                    owner["updated_at"],
                ),
            )
        return ApprovalRecord(
            approval_id=approval_id,
            session_id=session_id,
            run_id=run_id,
            step_index=int(step_index),
            action=str(action),
            state="pending",
            risk=str(risk),
            summary=str(summary)[:2000],
            diff=diff_text,
            diff_sha256=digest,
            payload=body,
            requested_at=now,
            requested_by=requested_by or str(owner["user_id"]),
            organization_id=str(owner["organization_id"]),
            workspace_id=str(owner["workspace_id"]),
            user_id=str(owner["user_id"]),
        )

    def get(self, approval_id: str, *, workspace_id: str | None = None) -> ApprovalRecord | None:
        clauses = ["id = ?"]
        params: list[Any] = [approval_id]
        if workspace_id is not None:
            clauses.append("workspace_id = ?")
            params.append(workspace_id)
        with self._connect() as connection:
            row = connection.execute(
                "SELECT * FROM approvals WHERE " + " AND ".join(clauses),
                tuple(params),
            ).fetchone()
        return self._row(row) if row else None

    def list(
        self,
        session_id: str | None = None,
        *,
        state: str | None = None,
        workspace_id: str | None = None,
        limit: int = 50,
    ) -> list[ApprovalRecord]:
        clauses: list[str] = []
        params: list[Any] = []
        if session_id:
            clauses.append("session_id = ?")
            params.append(session_id)
        if state:
            clauses.append("state = ?")
            params.append(state)
        if workspace_id is not None:
            clauses.append("workspace_id = ?")
            params.append(workspace_id)
        where = f" WHERE {' AND '.join(clauses)}" if clauses else ""
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT * FROM approvals" + where + " ORDER BY created_at DESC, id DESC LIMIT ?",
                (*params, max(1, limit)),
            ).fetchall()
        return [self._row(row) for row in rows]

    def decide(
        self,
        approval_id: str,
        decision: str,
        *,
        actor: str | None = None,
        note: str = "",
        workspace_id: str | None = None,
    ) -> ApprovalRecord:
        state = _DECISIONS.get(str(decision).strip().lower())
        if state is None:
            raise ApprovalError(f"unknown approval decision: {decision}")
        current = self.get(approval_id, workspace_id=workspace_id)
        if current is None:
            raise ApprovalNotFound(f"approval not found: {approval_id}")
        if current.state != "pending":
            raise ApprovalConflict(f"approval already {current.state}")
        now = datetime.now(UTC).isoformat()
        clauses = ["id = ?", "state = 'pending'"]
        params: list[Any] = [state, now, actor or "local", str(note)[:1000], now, approval_id]
        if workspace_id is not None:
            clauses.append("workspace_id = ?")
            params.append(workspace_id)
        with self._connect() as connection:
            cursor = connection.execute(
                "UPDATE approvals SET state = ?, decided_at = ?, decided_by = ?, reason = ?, "
                "updated_at = ? WHERE " + " AND ".join(clauses),
                tuple(params),
            )
        if cursor.rowcount == 0:
            raise ApprovalConflict("approval was already decided")
        updated = self.get(approval_id, workspace_id=workspace_id)
        if updated is None:
            raise ApprovalNotFound(f"approval not found: {approval_id}")
        return updated

    def decide_file(
        self,
        approval_id: str,
        path: str,
        decision: str,
        *,
        actor: str | None = None,
        note: str = "",
        workspace_id: str | None = None,
    ) -> ApprovalRecord:
        value = str(decision).strip().lower()
        if value in {"accept", "accepted", "approve", "approved"}:
            normalized = "accepted"
        elif value in {"reject", "rejected"}:
            normalized = "rejected"
        else:
            raise ApprovalError(f"unknown file decision: {decision}")
        current = self.get(approval_id, workspace_id=workspace_id)
        if current is None:
            raise ApprovalNotFound(f"approval not found: {approval_id}")
        if current.state != "pending":
            raise ApprovalConflict(f"approval already {current.state}")
        cleaned = str(path or "").strip()
        if cleaned not in current.files:
            raise ApprovalError(f"path not part of approval: {cleaned}")
        payload = dict(current.payload)
        decisions = dict(payload.get("file_decisions") or {})
        decisions[cleaned] = normalized
        payload["file_decisions"] = decisions
        now = datetime.now(UTC).isoformat()
        encoded = json.dumps(payload, sort_keys=True)
        clauses = ["id = ?", "state = 'pending'"]
        params: list[Any] = [encoded, now, approval_id]
        if workspace_id is not None:
            clauses.append("workspace_id = ?")
            params.append(workspace_id)
        with self._connect() as connection:
            cursor = connection.execute(
                "UPDATE approvals SET payload_json = ?, updated_at = ? WHERE "
                + " AND ".join(clauses),
                tuple(params),
            )
        if cursor.rowcount == 0:
            raise ApprovalConflict("approval was already decided")
        updated = self.get(approval_id, workspace_id=workspace_id)
        if updated is None:
            raise ApprovalNotFound(f"approval not found: {approval_id}")
        return updated

    def delete(self, session_id: str) -> int:
        with self._connect() as connection:
            cursor = connection.execute("DELETE FROM approvals WHERE session_id = ?", (session_id,))
        return int(cursor.rowcount)
