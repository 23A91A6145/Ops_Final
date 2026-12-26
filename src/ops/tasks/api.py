"""Task intake persistence and pipeline orchestration."""

from __future__ import annotations

import json
import sqlite3
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator

from ops.config import AppConfig
from ops.context.builder import ContextBuilder
from ops.data.ownership import DEFAULT_WORKSPACE_ID, ensure_ownership_columns, owner_values
from ops.index.retrieve import IndexStore, discover_index_paths, index_scope
from ops.project.profile import ProjectProfile, init_project, load_profile
from ops.secrets.store import SecretStore
from ops.uploads.extract import UploadManager
from ops.uploads.text import extract_chunks


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class UploadPayload(StrictModel):
    name: str
    content_base64: str
    media_type: str | None = None


class TaskCreate(StrictModel):
    text: str = Field(min_length=1, max_length=20_000)
    project_root: str = "."
    files: list[UploadPayload] = Field(default_factory=list)
    deadline: str | None = None
    mode: str | None = None
    privacy: str | None = None
    profile_id: str | None = None

    @field_validator("text")
    @classmethod
    def text_not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("text must not be blank")
        return value


@dataclass(frozen=True)
class TaskRecord:
    task_id: str
    text: str
    project_root: str
    status: str
    created_at: str
    deadline: str | None
    mode: str | None
    privacy: str | None
    plan: dict[str, Any] = field(default_factory=dict)
    steps: list[dict[str, Any]] = field(default_factory=list)
    artifacts: dict[str, str] = field(default_factory=dict)
    organization_id: str = ""
    workspace_id: str = ""
    user_id: str = ""

    def as_dict(self) -> dict[str, Any]:
        return {
            "task_id": self.task_id,
            "text": self.text,
            "project_root": self.project_root,
            "status": self.status,
            "created_at": self.created_at,
            "deadline": self.deadline,
            "mode": self.mode,
            "privacy": self.privacy,
            "plan": self.plan,
            "steps": self.steps,
            "artifacts": self.artifacts,
            "organization_id": self.organization_id,
            "workspace_id": self.workspace_id,
            "user_id": self.user_id,
        }


class TaskService:
    def __init__(
        self,
        config: AppConfig,
        *,
        secrets: SecretStore | None = None,
        uploads: UploadManager | None = None,
        index: IndexStore | None = None,
        builder: ContextBuilder | None = None,
    ) -> None:
        self.config = config
        self.workspace_root = Path(config.tasks.workspace_root).resolve()
        self.workspace_root.mkdir(parents=True, exist_ok=True)
        self.uploads = uploads or UploadManager(config)
        self.index = index or IndexStore(config.storage.index, config.index)
        self.builder = builder or ContextBuilder(config, self.index)
        self._secrets = secrets
        self.connection = sqlite3.connect(Path(config.storage.sqlite), timeout=5.0)
        self.connection.row_factory = sqlite3.Row
        self._init_db()

    def _init_db(self) -> None:
        self.connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS tasks (
                task_id TEXT PRIMARY KEY,
                text TEXT NOT NULL,
                project_root TEXT NOT NULL,
                status TEXT NOT NULL,
                created_at TEXT NOT NULL,
                deadline TEXT,
                mode TEXT,
                privacy TEXT,
                plan_json TEXT NOT NULL,
                steps_json TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS task_files (
                task_id TEXT NOT NULL,
                name TEXT NOT NULL,
                stored_path TEXT NOT NULL,
                sha256 TEXT NOT NULL,
                kind TEXT NOT NULL,
                status TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS task_artifacts (
                task_id TEXT NOT NULL,
                name TEXT NOT NULL,
                path TEXT NOT NULL,
                PRIMARY KEY (task_id, name)
            );
            """
        )
        ensure_ownership_columns(self.connection, "tasks")
        self.connection.commit()

    def _is_workspace_dir(self, path: Path) -> bool:
        name = path.name
        return name.startswith("workspace_") and name != DEFAULT_WORKSPACE_ID

    def _workspace_base(self, workspace_id: str | None) -> Path:
        if workspace_id is None or workspace_id == DEFAULT_WORKSPACE_ID:
            return self.workspace_root
        base = (self.workspace_root / workspace_id).resolve()
        if base != self.workspace_root and self.workspace_root not in base.parents:
            raise ValueError("project_root is outside workspace")
        base.mkdir(parents=True, exist_ok=True)
        return base

    def resolve_project_root(self, raw: str, *, workspace_id: str | None = None) -> Path:
        candidate = Path(raw)
        base = self._workspace_base(workspace_id)
        resolved = (candidate if candidate.is_absolute() else base / candidate).resolve()
        if resolved != base and base not in resolved.parents:
            raise ValueError("project_root is outside workspace")
        if workspace_id is None or workspace_id == DEFAULT_WORKSPACE_ID:
            try:
                relative = resolved.relative_to(self.workspace_root)
            except ValueError:
                pass
            else:
                if relative.parts and self._is_workspace_dir(
                    self.workspace_root / relative.parts[0]
                ):
                    raise ValueError("project_root is outside workspace")
        if not resolved.is_dir():
            if (
                workspace_id is not None
                and workspace_id != DEFAULT_WORKSPACE_ID
                and not candidate.is_absolute()
                and not resolved.exists()
            ):
                resolved.mkdir(parents=True, exist_ok=True)
            else:
                raise ValueError("project_root is not a directory")
        return resolved

    def _profile(self, root: Path) -> ProjectProfile:
        path = root / "ops.project.yaml"
        if path.exists():
            return load_profile(root)
        return init_project(root, write=False)

    def _decode_uploads(self, payload: list[UploadPayload]) -> list[Any]:
        from ops.uploads.extract import UploadItem

        items: list[Any] = []
        for file in payload:
            import base64
            import binascii

            try:
                data = base64.b64decode(file.content_base64, validate=True)
            except (binascii.Error, ValueError) as exc:
                raise ValueError(f"invalid base64 for {file.name}") from exc
            items.append(UploadItem(name=file.name, data=data, media_type=file.media_type))
        return items

    def _upload_excerpts(self, manifest: Any, session_dir: Path) -> list[str]:
        excerpts: list[str] = []
        for record in manifest.files:
            path = session_dir / record.stored_name
            chunks = extract_chunks(path, doc_id=record.sha256[:8], source="upload")
            for chunk in chunks[:2]:
                excerpts.append(f"{record.name}:{chunk.line_start}: {chunk.text[:600]}")
        return excerpts

    def submit(
        self,
        request: TaskCreate,
        *,
        user_id: str | None = None,
        workspace_id: str | None = None,
    ) -> TaskRecord:
        root = self.resolve_project_root(request.project_root, workspace_id=workspace_id)
        if len(request.text) > self.config.tasks.max_task_text_chars:
            raise ValueError("task text exceeds configured limit")
        task_id = f"task-{uuid.uuid4().hex}"
        created_at = datetime.now(UTC).isoformat()
        manifest = self.uploads.extract(
            self._decode_uploads(request.files),
            session_id=task_id,
            workspace_id=workspace_id,
            user_id=user_id,
        )
        session_dir = self.uploads.root / task_id
        profile = self._profile(root)
        workspace_scope = workspace_id or DEFAULT_WORKSPACE_ID
        index_scope_value = index_scope(workspace_scope, root)
        if self.config.index.enabled:
            paths = discover_index_paths(root, profile.index.exclude_globs)
            self.index.index(
                root,
                paths,
                exclude_globs=profile.index.exclude_globs,
                scope=index_scope_value,
            )
        pinned = self._upload_excerpts(manifest, session_dir)
        languages = ",".join(profile.languages)
        commands = json.dumps(profile.commands, sort_keys=True)
        summary = f"languages={languages}; commands={commands}"
        context = self.builder.build(
            request.text,
            project_summary=summary,
            plan_summary="Prepare context, inspect project, then propose next safe step.",
            tool_outputs=[f"upload files={len(manifest.files)} skipped={len(manifest.skipped)}"],
            pinned=pinned,
            project_root=str(root),
            workspace_id=workspace_scope,
            user_id=user_id or "local",
        )
        artifact_dir = session_dir
        artifact_dir.mkdir(parents=True, exist_ok=True)
        context_path = artifact_dir / "context.json"
        manifest_path = artifact_dir / "manifest.json"
        self._write_json(context_path, context.as_dict())
        self._write_json(manifest_path, manifest.as_dict())
        plan = {
            "steps": [
                {"id": "prepare", "status": "complete"},
                {"id": "route", "status": "pending"},
            ]
        }
        steps = [
            {"id": "extract", "status": "complete", "files": len(manifest.files)},
            {"id": "index", "status": "complete" if self.config.index.enabled else "skipped"},
            {"id": "context", "status": "complete", "tokens": context.token_count},
        ]
        owner = owner_values(user_id, workspace_id)
        self.connection.execute(
            "INSERT INTO tasks(task_id, text, project_root, status, created_at, "
            "deadline, mode, privacy, plan_json, steps_json, "
            "organization_id, workspace_id, user_id, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                task_id,
                request.text,
                str(root),
                "ready",
                created_at,
                request.deadline,
                request.mode,
                request.privacy,
                json.dumps(plan, sort_keys=True),
                json.dumps(steps, sort_keys=True),
                owner["organization_id"],
                owner["workspace_id"],
                owner["user_id"],
                owner["updated_at"],
            ),
        )
        for record in manifest.files:
            self.connection.execute(
                "INSERT INTO task_files(task_id, name, stored_path, sha256, kind, status) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (
                    task_id,
                    record.name,
                    record.stored_name,
                    record.sha256,
                    record.kind,
                    record.status,
                ),
            )
        for name, path in {"context": context_path, "manifest": manifest_path}.items():
            self.connection.execute(
                "INSERT INTO task_artifacts(task_id, name, path) VALUES (?, ?, ?)",
                (task_id, name, str(path)),
            )
        self.connection.commit()
        return self.get(task_id)

    def _write_json(self, path: Path, value: Any) -> None:
        path.write_text(json.dumps(value, indent=2, sort_keys=True), encoding="utf-8")
        path.chmod(0o600)

    def get(self, task_id: str, *, workspace_id: str | None = None) -> TaskRecord:
        if workspace_id:
            row = self.connection.execute(
                "SELECT * FROM tasks WHERE task_id = ? AND workspace_id = ?",
                (task_id, workspace_id),
            ).fetchone()
        else:
            row = self.connection.execute(
                "SELECT * FROM tasks WHERE task_id = ?", (task_id,)
            ).fetchone()
        if row is None:
            raise KeyError(f"task not found: {task_id}")
        artifact_rows = self.connection.execute(
            "SELECT name, path FROM task_artifacts WHERE task_id = ?", (task_id,)
        ).fetchall()
        return TaskRecord(
            task_id=str(row["task_id"]),
            text=str(row["text"]),
            project_root=str(row["project_root"]),
            status=str(row["status"]),
            created_at=str(row["created_at"]),
            deadline=str(row["deadline"]) if row["deadline"] else None,
            mode=str(row["mode"]) if row["mode"] else None,
            privacy=str(row["privacy"]) if row["privacy"] else None,
            plan=json.loads(str(row["plan_json"])),
            steps=json.loads(str(row["steps_json"])),
            artifacts={str(item["name"]): str(item["path"]) for item in artifact_rows},
            organization_id=str(row["organization_id"]),
            workspace_id=str(row["workspace_id"]),
            user_id=str(row["user_id"]),
        )

    def list_tasks(self, limit: int = 20, *, workspace_id: str | None = None) -> list[TaskRecord]:
        if workspace_id:
            rows = self.connection.execute(
                "SELECT task_id FROM tasks WHERE workspace_id = ? ORDER BY created_at DESC LIMIT ?",
                (workspace_id, limit),
            ).fetchall()
        else:
            rows = self.connection.execute(
                "SELECT task_id FROM tasks ORDER BY created_at DESC LIMIT ?", (limit,)
            ).fetchall()
        return [self.get(str(row["task_id"]), workspace_id=workspace_id) for row in rows]

    def close(self) -> None:
        self.connection.close()

    def __del__(self) -> None:
        try:
            self.close()
        except Exception:
            pass
