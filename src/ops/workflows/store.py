"""Persistent SDLC workflow board with labelled citations and approval gates."""

from __future__ import annotations

import json
import sqlite3
import time
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from ops.memory.files import redact_secrets

APPROVAL_STAGES = ("research", "planning", "implementation", "verification", "review", "release")
TASK_STATUSES = ("todo", "in_progress", "blocked", "done")
PRIORITIES = ("low", "medium", "high")
RISK_LEVELS = ("low", "medium", "high")
CITATION_LABELS = ("fact", "assumption")
GATE_STATES = ("pending", "approved", "rejected")
WORKFLOW_STATES = ("planned", "active", "blocked", "release_ready", "completed")


class WorkflowError(ValueError):
    pass


class WorkflowNotFound(WorkflowError):
    pass


class WorkflowConflict(WorkflowError):
    pass


def _now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def _clean(value: str, field: str, *, max_chars: int, required: bool = True) -> str:
    text = redact_secrets(str(value or "")).strip()
    if required and not text:
        raise WorkflowError(f"{field} is required")
    if len(text) > max_chars:
        raise WorkflowError(f"{field} exceeds {max_chars} characters")
    return text


@dataclass(frozen=True)
class Workflow:
    workflow_id: str
    workspace_id: str
    title: str
    goal: str
    project_root: str
    status: str
    created_by: str
    created_at: str
    updated_at: str

    def as_dict(self) -> dict[str, Any]:
        return {
            "workflow_id": self.workflow_id,
            "workspace_id": self.workspace_id,
            "title": self.title,
            "goal": self.goal,
            "project_root": self.project_root,
            "status": self.status,
            "created_by": self.created_by,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }


@dataclass(frozen=True)
class WorkflowTask:
    task_id: str
    workflow_id: str
    workspace_id: str
    title: str
    stage: str
    status: str
    priority: str
    risk: str
    estimate_minutes: int | None
    created_at: str
    updated_at: str

    def as_dict(self) -> dict[str, Any]:
        return {
            "task_id": self.task_id,
            "workflow_id": self.workflow_id,
            "workspace_id": self.workspace_id,
            "title": self.title,
            "stage": self.stage,
            "status": self.status,
            "priority": self.priority,
            "risk": self.risk,
            "estimate_minutes": self.estimate_minutes,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }


@dataclass(frozen=True)
class WorkflowCitation:
    citation_id: str
    workflow_id: str
    workspace_id: str
    claim: str
    label: str
    source_url: str | None
    excerpt: str | None
    created_by: str
    created_at: str

    def as_dict(self) -> dict[str, Any]:
        return {
            "citation_id": self.citation_id,
            "workflow_id": self.workflow_id,
            "workspace_id": self.workspace_id,
            "claim": self.claim,
            "label": self.label,
            "source_url": self.source_url,
            "excerpt": self.excerpt,
            "created_by": self.created_by,
            "created_at": self.created_at,
        }


@dataclass(frozen=True)
class WorkflowGate:
    gate_id: str
    workflow_id: str
    workspace_id: str
    name: str
    risk: str
    summary: str
    state: str
    requested_by: str
    decided_by: str | None
    note: str
    created_at: str
    decided_at: str | None

    def as_dict(self) -> dict[str, Any]:
        return {
            "gate_id": self.gate_id,
            "workflow_id": self.workflow_id,
            "workspace_id": self.workspace_id,
            "name": self.name,
            "risk": self.risk,
            "summary": self.summary,
            "state": self.state,
            "requested_by": self.requested_by,
            "decided_by": self.decided_by,
            "note": self.note,
            "created_at": self.created_at,
            "decided_at": self.decided_at,
        }


class WorkflowStore:
    def __init__(
        self,
        path: str | Path,
        *,
        max_tasks: int = 200,
        max_citations: int = 100,
        max_gates: int = 100,
    ) -> None:
        self.path = Path(path)
        self.max_tasks = max(1, max_tasks)
        self.max_citations = max(1, max_citations)
        self.max_gates = max(1, max_gates)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.connection = sqlite3.connect(self.path, timeout=5.0)
        self.connection.row_factory = sqlite3.Row
        self._init()

    def _init(self) -> None:
        self.connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS workflows (
                workflow_id TEXT PRIMARY KEY,
                workspace_id TEXT NOT NULL,
                title TEXT NOT NULL,
                goal TEXT NOT NULL,
                project_root TEXT NOT NULL,
                status TEXT NOT NULL,
                created_by TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS workflows_scope_idx
            ON workflows(workspace_id, updated_at DESC);
            CREATE TABLE IF NOT EXISTS workflow_tasks (
                task_id TEXT PRIMARY KEY,
                workflow_id TEXT NOT NULL REFERENCES workflows(workflow_id) ON DELETE CASCADE,
                workspace_id TEXT NOT NULL,
                title TEXT NOT NULL,
                stage TEXT NOT NULL,
                status TEXT NOT NULL,
                priority TEXT NOT NULL,
                risk TEXT NOT NULL,
                estimate_minutes INTEGER,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS workflow_tasks_board_idx
            ON workflow_tasks(workflow_id, stage, created_at);
            CREATE TABLE IF NOT EXISTS workflow_citations (
                citation_id TEXT PRIMARY KEY,
                workflow_id TEXT NOT NULL REFERENCES workflows(workflow_id) ON DELETE CASCADE,
                workspace_id TEXT NOT NULL,
                claim TEXT NOT NULL,
                label TEXT NOT NULL,
                source_url TEXT,
                excerpt TEXT,
                created_by TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS workflow_citations_scope_idx
            ON workflow_citations(workflow_id, created_at);
            CREATE TABLE IF NOT EXISTS workflow_gates (
                gate_id TEXT PRIMARY KEY,
                workflow_id TEXT NOT NULL REFERENCES workflows(workflow_id) ON DELETE CASCADE,
                workspace_id TEXT NOT NULL,
                name TEXT NOT NULL,
                risk TEXT NOT NULL,
                summary TEXT NOT NULL,
                state TEXT NOT NULL,
                requested_by TEXT NOT NULL,
                decided_by TEXT,
                note TEXT NOT NULL,
                created_at TEXT NOT NULL,
                decided_at TEXT
            );
            CREATE INDEX IF NOT EXISTS workflow_gates_scope_idx
            ON workflow_gates(workflow_id, state, created_at);
            """
        )
        self.connection.commit()

    @staticmethod
    def _scope(workspace_id: str) -> str:
        workspace = str(workspace_id or "").strip()
        if not workspace:
            raise WorkflowError("workspace scope is required")
        return workspace

    def _workflow(self, row: sqlite3.Row) -> Workflow:
        return Workflow(
            workflow_id=str(row["workflow_id"]),
            workspace_id=str(row["workspace_id"]),
            title=str(row["title"]),
            goal=str(row["goal"]),
            project_root=str(row["project_root"]),
            status=str(row["status"]),
            created_by=str(row["created_by"]),
            created_at=str(row["created_at"]),
            updated_at=str(row["updated_at"]),
        )

    def _task(self, row: sqlite3.Row) -> WorkflowTask:
        estimate = row["estimate_minutes"]
        return WorkflowTask(
            task_id=str(row["task_id"]),
            workflow_id=str(row["workflow_id"]),
            workspace_id=str(row["workspace_id"]),
            title=str(row["title"]),
            stage=str(row["stage"]),
            status=str(row["status"]),
            priority=str(row["priority"]),
            risk=str(row["risk"]),
            estimate_minutes=int(estimate) if estimate is not None else None,
            created_at=str(row["created_at"]),
            updated_at=str(row["updated_at"]),
        )

    def _citation(self, row: sqlite3.Row) -> WorkflowCitation:
        return WorkflowCitation(
            citation_id=str(row["citation_id"]),
            workflow_id=str(row["workflow_id"]),
            workspace_id=str(row["workspace_id"]),
            claim=str(row["claim"]),
            label=str(row["label"]),
            source_url=str(row["source_url"]) if row["source_url"] is not None else None,
            excerpt=str(row["excerpt"]) if row["excerpt"] is not None else None,
            created_by=str(row["created_by"]),
            created_at=str(row["created_at"]),
        )

    def _gate(self, row: sqlite3.Row) -> WorkflowGate:
        return WorkflowGate(
            gate_id=str(row["gate_id"]),
            workflow_id=str(row["workflow_id"]),
            workspace_id=str(row["workspace_id"]),
            name=str(row["name"]),
            risk=str(row["risk"]),
            summary=str(row["summary"]),
            state=str(row["state"]),
            requested_by=str(row["requested_by"]),
            decided_by=str(row["decided_by"]) if row["decided_by"] is not None else None,
            note=str(row["note"]),
            created_at=str(row["created_at"]),
            decided_at=str(row["decided_at"]) if row["decided_at"] is not None else None,
        )

    def create(
        self,
        *,
        workspace_id: str,
        title: str,
        goal: str,
        project_root: str,
        created_by: str,
    ) -> Workflow:
        workspace = self._scope(workspace_id)
        clean_title = _clean(title, "title", max_chars=160)
        clean_goal = _clean(goal, "goal", max_chars=4000)
        root = Path(project_root).resolve()
        now = _now()
        workflow = Workflow(
            workflow_id=f"wf-{uuid.uuid4().hex[:16]}",
            workspace_id=workspace,
            title=clean_title,
            goal=clean_goal,
            project_root=str(root),
            status="planned",
            created_by=_clean(created_by, "actor", max_chars=200),
            created_at=now,
            updated_at=now,
        )
        with self.connection:
            self.connection.execute(
                "INSERT INTO workflows(workflow_id, workspace_id, title, goal, project_root, "
                "status, created_by, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    workflow.workflow_id,
                    workflow.workspace_id,
                    workflow.title,
                    workflow.goal,
                    workflow.project_root,
                    workflow.status,
                    workflow.created_by,
                    workflow.created_at,
                    workflow.updated_at,
                ),
            )
        return workflow

    def list_workflows(
        self, *, workspace_id: str, status: str | None = None, limit: int = 50
    ) -> list[Workflow]:
        workspace = self._scope(workspace_id)
        count = max(1, min(200, limit))
        if status:
            if status not in WORKFLOW_STATES:
                raise WorkflowError("unknown workflow status")
            rows = self.connection.execute(
                "SELECT * FROM workflows WHERE workspace_id = ? AND status = ? "
                "ORDER BY updated_at DESC, rowid DESC LIMIT ?",
                (workspace, status, count),
            ).fetchall()
        else:
            rows = self.connection.execute(
                "SELECT * FROM workflows WHERE workspace_id = ? "
                "ORDER BY updated_at DESC, rowid DESC LIMIT ?",
                (workspace, count),
            ).fetchall()
        return [self._workflow(row) for row in rows]

    def get(self, workflow_id: str, *, workspace_id: str) -> Workflow:
        workspace = self._scope(workspace_id)
        row = self.connection.execute(
            "SELECT * FROM workflows WHERE workflow_id = ? AND workspace_id = ?",
            (workflow_id, workspace),
        ).fetchone()
        if row is None:
            raise WorkflowNotFound("workflow not found")
        return self._workflow(row)

    def set_status(self, workflow_id: str, *, workspace_id: str, status: str) -> Workflow:
        workspace = self._scope(workspace_id)
        if status not in WORKFLOW_STATES:
            raise WorkflowError("unknown workflow status")
        self.get(workflow_id, workspace_id=workspace)
        now = _now()
        with self.connection:
            self.connection.execute(
                "UPDATE workflows SET status = ?, updated_at = ? "
                "WHERE workflow_id = ? AND workspace_id = ?",
                (status, now, workflow_id, workspace),
            )
        return self.get(workflow_id, workspace_id=workspace)

    def _touch(self, workflow_id: str, workspace_id: str) -> None:
        self.connection.execute(
            "UPDATE workflows SET updated_at = ? WHERE workflow_id = ? AND workspace_id = ?",
            (_now(), workflow_id, workspace_id),
        )

    def add_task(
        self,
        *,
        workflow_id: str,
        workspace_id: str,
        title: str,
        stage: str = "planning",
        status: str = "todo",
        priority: str = "medium",
        risk: str = "medium",
        estimate_minutes: int | None = None,
    ) -> WorkflowTask:
        workspace = self._scope(workspace_id)
        self.get(workflow_id, workspace_id=workspace)
        clean_title = _clean(title, "title", max_chars=200)
        if stage not in APPROVAL_STAGES:
            raise WorkflowError("unknown workflow stage")
        if status not in TASK_STATUSES:
            raise WorkflowError("unknown task status")
        if priority not in PRIORITIES:
            raise WorkflowError("unknown task priority")
        if risk not in RISK_LEVELS:
            raise WorkflowError("unknown task risk")
        if estimate_minutes is not None:
            if (
                isinstance(estimate_minutes, bool)
                or estimate_minutes < 1
                or estimate_minutes > 100000
            ):
                raise WorkflowError("estimate_minutes must be between 1 and 100000")
        if self._task_count(workflow_id, workspace) >= self.max_tasks:
            raise WorkflowError(f"workflow task limit of {self.max_tasks} reached")
        now = _now()
        task = WorkflowTask(
            task_id=f"wft-{uuid.uuid4().hex[:16]}",
            workflow_id=workflow_id,
            workspace_id=workspace,
            title=clean_title,
            stage=stage,
            status=status,
            priority=priority,
            risk=risk,
            estimate_minutes=estimate_minutes,
            created_at=now,
            updated_at=now,
        )
        with self.connection:
            self.connection.execute(
                "INSERT INTO workflow_tasks(task_id, workflow_id, workspace_id, title, stage, "
                "status, priority, risk, estimate_minutes, created_at, updated_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    task.task_id,
                    task.workflow_id,
                    task.workspace_id,
                    task.title,
                    task.stage,
                    task.status,
                    task.priority,
                    task.risk,
                    task.estimate_minutes,
                    task.created_at,
                    task.updated_at,
                ),
            )
            self._touch(workflow_id, workspace)
        return task

    def _task_count(self, workflow_id: str, workspace_id: str) -> int:
        row = self.connection.execute(
            "SELECT COUNT(*) AS count FROM workflow_tasks "
            "WHERE workflow_id = ? AND workspace_id = ?",
            (workflow_id, workspace_id),
        ).fetchone()
        return int(row["count"]) if row is not None else 0

    def update_task(
        self,
        task_id: str,
        *,
        workflow_id: str,
        workspace_id: str,
        title: str | None = None,
        stage: str | None = None,
        status: str | None = None,
        priority: str | None = None,
        risk: str | None = None,
        estimate_minutes: int | None = None,
        clear_estimate: bool = False,
    ) -> WorkflowTask:
        workspace = self._scope(workspace_id)
        self.get(workflow_id, workspace_id=workspace)
        row = self.connection.execute(
            "SELECT * FROM workflow_tasks WHERE task_id = ? "
            "AND workflow_id = ? AND workspace_id = ?",
            (task_id, workflow_id, workspace),
        ).fetchone()
        if row is None:
            raise WorkflowNotFound("workflow task not found")
        current = self._task(row)
        next_title = _clean(title, "title", max_chars=200) if title is not None else current.title
        next_stage = stage if stage is not None else current.stage
        next_status = status if status is not None else current.status
        next_priority = priority if priority is not None else current.priority
        next_risk = risk if risk is not None else current.risk
        if next_stage not in APPROVAL_STAGES:
            raise WorkflowError("unknown workflow stage")
        if next_status not in TASK_STATUSES:
            raise WorkflowError("unknown task status")
        if next_priority not in PRIORITIES:
            raise WorkflowError("unknown task priority")
        if next_risk not in RISK_LEVELS:
            raise WorkflowError("unknown task risk")
        if clear_estimate:
            next_estimate = None
        elif estimate_minutes is not None:
            if (
                isinstance(estimate_minutes, bool)
                or estimate_minutes < 1
                or estimate_minutes > 100000
            ):
                raise WorkflowError("estimate_minutes must be between 1 and 100000")
            next_estimate = estimate_minutes
        else:
            next_estimate = current.estimate_minutes
        now = _now()
        with self.connection:
            self.connection.execute(
                "UPDATE workflow_tasks SET title = ?, stage = ?, status = ?, priority = ?, "
                "risk = ?, estimate_minutes = ?, updated_at = ? WHERE task_id = ?",
                (
                    next_title,
                    next_stage,
                    next_status,
                    next_priority,
                    next_risk,
                    next_estimate,
                    now,
                    task_id,
                ),
            )
            self._touch(workflow_id, workspace)
        return WorkflowTask(
            task_id=current.task_id,
            workflow_id=current.workflow_id,
            workspace_id=current.workspace_id,
            title=next_title,
            stage=next_stage,
            status=next_status,
            priority=next_priority,
            risk=next_risk,
            estimate_minutes=next_estimate,
            created_at=current.created_at,
            updated_at=now,
        )

    def list_tasks(self, workflow_id: str, *, workspace_id: str) -> list[WorkflowTask]:
        workspace = self._scope(workspace_id)
        self.get(workflow_id, workspace_id=workspace)
        rows = self.connection.execute(
            "SELECT * FROM workflow_tasks WHERE workflow_id = ? AND workspace_id = ? "
            "ORDER BY CASE stage WHEN 'research' THEN 0 WHEN 'planning' THEN 1 "
            "WHEN 'implementation' THEN 2 WHEN 'verification' THEN 3 "
            "WHEN 'review' THEN 4 ELSE 5 END, created_at, rowid",
            (workflow_id, workspace),
        ).fetchall()
        return [self._task(row) for row in rows]

    def add_citation(
        self,
        *,
        workflow_id: str,
        workspace_id: str,
        claim: str,
        label: str,
        source_url: str | None,
        excerpt: str | None,
        created_by: str,
    ) -> WorkflowCitation:
        workspace = self._scope(workspace_id)
        self.get(workflow_id, workspace_id=workspace)
        clean_claim = _clean(claim, "claim", max_chars=2000)
        clean_label = str(label or "").strip().lower()
        if clean_label not in CITATION_LABELS:
            raise WorkflowError("citation label must be fact or assumption")
        url = _clean(source_url or "", "source_url", max_chars=2048, required=False)
        text = _clean(excerpt or "", "excerpt", max_chars=4000, required=False)
        if clean_label == "fact":
            if not url or not text:
                raise WorkflowError("fact citations require a source_url and excerpt")
            parsed = urlparse(url)
            if parsed.scheme not in {"http", "https"} or not parsed.netloc or parsed.username:
                raise WorkflowError(
                    "fact citation source_url must be an http(s) URL without credentials"
                )
        if url:
            parsed = urlparse(url)
            if parsed.scheme not in {"http", "https"} or not parsed.netloc or parsed.username:
                raise WorkflowError(
                    "citation source_url must be an http(s) URL without credentials"
                )
        count = self.connection.execute(
            "SELECT COUNT(*) AS count FROM workflow_citations WHERE workflow_id = ?",
            (workflow_id,),
        ).fetchone()
        if count is not None and int(count["count"]) >= self.max_citations:
            raise WorkflowError(f"citation limit of {self.max_citations} reached")
        now = _now()
        citation = WorkflowCitation(
            citation_id=f"wfc-{uuid.uuid4().hex[:16]}",
            workflow_id=workflow_id,
            workspace_id=workspace,
            claim=clean_claim,
            label=clean_label,
            source_url=url or None,
            excerpt=text or None,
            created_by=_clean(created_by, "actor", max_chars=200),
            created_at=now,
        )
        with self.connection:
            self.connection.execute(
                "INSERT INTO workflow_citations(citation_id, workflow_id, workspace_id, claim, "
                "label, source_url, excerpt, created_by, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    citation.citation_id,
                    citation.workflow_id,
                    citation.workspace_id,
                    citation.claim,
                    citation.label,
                    citation.source_url,
                    citation.excerpt,
                    citation.created_by,
                    citation.created_at,
                ),
            )
            self._touch(workflow_id, workspace)
        return citation

    def list_citations(self, workflow_id: str, *, workspace_id: str) -> list[WorkflowCitation]:
        workspace = self._scope(workspace_id)
        self.get(workflow_id, workspace_id=workspace)
        rows = self.connection.execute(
            "SELECT * FROM workflow_citations WHERE workflow_id = ? AND workspace_id = ? "
            "ORDER BY created_at, rowid",
            (workflow_id, workspace),
        ).fetchall()
        return [self._citation(row) for row in rows]

    def add_gate(
        self,
        *,
        workflow_id: str,
        workspace_id: str,
        name: str,
        risk: str,
        summary: str,
        requested_by: str,
    ) -> WorkflowGate:
        workspace = self._scope(workspace_id)
        self.get(workflow_id, workspace_id=workspace)
        clean_name = _clean(name, "name", max_chars=120).lower()
        if clean_name not in APPROVAL_STAGES and clean_name != "merge":
            raise WorkflowError("gate name must be a workflow stage or merge")
        if risk not in RISK_LEVELS:
            raise WorkflowError("unknown gate risk")
        clean_summary = _clean(summary, "summary", max_chars=4000)
        gate_count = self.connection.execute(
            "SELECT COUNT(*) AS count FROM workflow_gates WHERE workflow_id = ?",
            (workflow_id,),
        ).fetchone()
        if gate_count is not None and int(gate_count["count"]) >= self.max_gates:
            raise WorkflowError(f"gate limit of {self.max_gates} reached")
        now = _now()
        gate = WorkflowGate(
            gate_id=f"wfg-{uuid.uuid4().hex[:16]}",
            workflow_id=workflow_id,
            workspace_id=workspace,
            name=clean_name,
            risk=risk,
            summary=clean_summary,
            state="pending",
            requested_by=_clean(requested_by, "actor", max_chars=200),
            decided_by=None,
            note="",
            created_at=now,
            decided_at=None,
        )
        with self.connection:
            self.connection.execute(
                "INSERT INTO workflow_gates(gate_id, workflow_id, workspace_id, name, risk, "
                "summary, state, requested_by, decided_by, note, created_at, decided_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    gate.gate_id,
                    gate.workflow_id,
                    gate.workspace_id,
                    gate.name,
                    gate.risk,
                    gate.summary,
                    gate.state,
                    gate.requested_by,
                    gate.decided_by,
                    gate.note,
                    gate.created_at,
                    gate.decided_at,
                ),
            )
            self._touch(workflow_id, workspace)
        return gate

    def list_gates(self, workflow_id: str, *, workspace_id: str) -> list[WorkflowGate]:
        workspace = self._scope(workspace_id)
        self.get(workflow_id, workspace_id=workspace)
        rows = self.connection.execute(
            "SELECT * FROM workflow_gates WHERE workflow_id = ? AND workspace_id = ? "
            "ORDER BY created_at, rowid",
            (workflow_id, workspace),
        ).fetchall()
        return [self._gate(row) for row in rows]

    def decide_gate(
        self,
        gate_id: str,
        *,
        workflow_id: str,
        workspace_id: str,
        decision: str,
        actor: str,
        note: str = "",
    ) -> WorkflowGate:
        workspace = self._scope(workspace_id)
        self.get(workflow_id, workspace_id=workspace)
        row = self.connection.execute(
            "SELECT * FROM workflow_gates WHERE gate_id = ? "
            "AND workflow_id = ? AND workspace_id = ?",
            (gate_id, workflow_id, workspace),
        ).fetchone()
        if row is None:
            raise WorkflowNotFound("workflow gate not found")
        gate = self._gate(row)
        if gate.state != "pending":
            raise WorkflowConflict(f"gate already {gate.state}")
        if decision not in {"approve", "reject"}:
            raise WorkflowError("decision must be approve or reject")
        next_state = "approved" if decision == "approve" else "rejected"
        now = _now()
        clean_note = _clean(note, "note", max_chars=2000, required=False)
        clean_actor = _clean(actor, "actor", max_chars=200)
        with self.connection:
            cursor = self.connection.execute(
                "UPDATE workflow_gates SET state = ?, decided_by = ?, note = ?, decided_at = ? "
                "WHERE gate_id = ? AND state = 'pending'",
                (next_state, clean_actor, clean_note, now, gate_id),
            )
            if cursor.rowcount == 0:
                raise WorkflowConflict("gate was already decided")
            self._touch(workflow_id, workspace)
        return WorkflowGate(
            gate_id=gate.gate_id,
            workflow_id=gate.workflow_id,
            workspace_id=gate.workspace_id,
            name=gate.name,
            risk=gate.risk,
            summary=gate.summary,
            state=next_state,
            requested_by=gate.requested_by,
            decided_by=clean_actor,
            note=clean_note,
            created_at=gate.created_at,
            decided_at=now,
        )

    def snapshot(self, workflow_id: str, *, workspace_id: str) -> dict[str, Any]:
        workflow = self.get(workflow_id, workspace_id=workspace_id)
        tasks = self.list_tasks(workflow_id, workspace_id=workspace_id)
        citations = self.list_citations(workflow_id, workspace_id=workspace_id)
        gates = self.list_gates(workflow_id, workspace_id=workspace_id)
        current = self.connection.execute(
            "SELECT * FROM workflows WHERE workflow_id = ? AND workspace_id = ?",
            (workflow_id, workspace_id),
        ).fetchone()
        if current is None:
            raise WorkflowNotFound("workflow not found")
        payload = workflow.as_dict()
        payload["updated_at"] = str(current["updated_at"])
        return {
            "workflow": payload,
            "tasks": [task.as_dict() for task in tasks],
            "citations": [citation.as_dict() for citation in citations],
            "gates": [gate.as_dict() for gate in gates],
        }

    def delete_workflow(self, workflow_id: str, *, workspace_id: str) -> bool:
        workspace = self._scope(workspace_id)
        self.get(workflow_id, workspace_id=workspace)
        with self.connection:
            self.connection.execute(
                "DELETE FROM workflows WHERE workflow_id = ? AND workspace_id = ?",
                (workflow_id, workspace),
            )
        return True

    def close(self) -> None:
        self.connection.close()

    def __del__(self) -> None:
        try:
            self.close()
        except Exception:
            pass


def parse_json_list(value: Any) -> list[str]:
    if isinstance(value, list):
        return [str(item) for item in value if isinstance(item, (str, int, float))]
    try:
        decoded = json.loads(value) if isinstance(value, str) else []
    except ValueError:
        return []
    return [str(item) for item in decoded] if isinstance(decoded, list) else []
