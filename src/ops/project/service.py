"""Domain service for project lifecycle, import, and workspace-scoped overview."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from ops.agents.git_tools import GitError, clone_repository
from ops.auth.service import DEFAULT_WORKSPACE_ID, AuthStore
from ops.config import AppConfig
from ops.memory.project import ProjectMemoryStore
from ops.project.store import (
    ProjectConflict,
    ProjectError,
    ProjectNotFound,
    ProjectRecord,
    ProjectStore,
    project_id_for,
)
from ops.tasks.api import TaskService
from ops.workflows.store import WorkflowError, WorkflowStore


class ProjectService:
    """Coordinates project persistence with existing task, memory, and workflow stores."""

    def __init__(
        self,
        config: AppConfig,
        *,
        tasks: TaskService,
        store: ProjectStore,
        memory: ProjectMemoryStore,
        workflows: WorkflowStore,
        auth: AuthStore,
    ) -> None:
        self.config = config
        self.tasks = tasks
        self.store = store
        self.memory = memory
        self.workflows = workflows
        self.auth = auth

    def _resolve_root(self, raw: str | None, workspace_id: str) -> Path:
        try:
            base = self.tasks._workspace_base(workspace_id)
        except ValueError as exc:
            raise ProjectError(str(exc)) from exc
        candidate = Path(raw or ".")
        resolved = (candidate if candidate.is_absolute() else base / candidate).resolve()
        if resolved != base and base not in resolved.parents:
            raise ProjectError("project_root is outside workspace")
        if workspace_id == DEFAULT_WORKSPACE_ID:
            try:
                relative = resolved.relative_to(self.tasks.workspace_root)
            except ValueError:
                relative = None
            if (
                relative is not None
                and relative.parts
                and self.tasks._is_workspace_dir(self.tasks.workspace_root / relative.parts[0])
            ):
                raise ProjectError("project_root is outside workspace")
        if resolved.exists() and not resolved.is_dir():
            raise ProjectError("project root must be a directory")
        return resolved

    def list_projects(
        self, workspace_id: str, *, include_archived: bool = False, limit: int = 200
    ) -> list[ProjectRecord]:
        stored = self.store.list_projects(
            workspace_id, include_archived=True, limit=max(limit, 500)
        )
        known_roots = {record.root_path: record for record in stored}
        merged: list[ProjectRecord] = []
        for record in stored:
            if record.status == "archived" and not include_archived:
                continue
            merged.append(record)
        tasks = self.tasks.list_tasks(limit=500, workspace_id=workspace_id)
        legacy_roots: dict[str, str] = {}
        for task in tasks:
            known = legacy_roots.get(task.project_root)
            if known is None or task.created_at < known:
                legacy_roots[task.project_root] = task.created_at
        for root, created_at in legacy_roots.items():
            if root in known_roots:
                continue
            merged.append(
                ProjectRecord(
                    project_id=project_id_for(workspace_id, root),
                    name=Path(root).name or root,
                    root_path=root,
                    workspace_id=workspace_id,
                    description="",
                    status="active",
                    repo_url="",
                    default_branch="",
                    user_id=None,
                    created_at=created_at,
                    updated_at=created_at,
                )
            )
        merged.sort(key=lambda record: (record.created_at, record.project_id), reverse=True)
        return merged[: max(1, min(int(limit), 500))]

    def get_project(self, project_id: str, *, workspace_id: str) -> ProjectRecord:
        stored = self._find_stored(project_id, workspace_id)
        if stored is not None:
            return stored
        legacy = self._legacy_project(project_id, workspace_id)
        if legacy is not None:
            return legacy
        raise ProjectNotFound(f"project not found: {project_id}")

    def _find_stored(self, project_id: str, workspace_id: str) -> ProjectRecord | None:
        try:
            return self.store.get_project(project_id, workspace_id=workspace_id)
        except ProjectNotFound:
            return None

    def _legacy_project(self, project_id: str, workspace_id: str) -> ProjectRecord | None:
        for record in self.list_projects(workspace_id, include_archived=True, limit=500):
            if record.project_id == project_id:
                return record
        return None

    def create_project(
        self,
        *,
        workspace_id: str,
        user_id: str | None,
        name: str,
        root: str | None,
        description: str = "",
        create_directory: bool = True,
    ) -> ProjectRecord:
        resolved = self._resolve_root(root, workspace_id)
        existing = self.store.find_by_root(workspace_id, str(resolved))
        if existing is not None:
            raise ProjectConflict("a project already exists for this root path")
        if not resolved.exists():
            if not create_directory:
                raise ProjectError("project root does not exist")
            try:
                resolved.mkdir(parents=True, exist_ok=True)
            except OSError as exc:
                raise ProjectError(f"could not create project root: {exc}") from exc
        return self.store.create_project(
            workspace_id=workspace_id,
            user_id=user_id,
            name=name,
            root_path=str(resolved),
            description=description,
            project_id=project_id_for(workspace_id, resolved),
        )

    def import_repository(
        self,
        *,
        workspace_id: str,
        user_id: str | None,
        url: str,
        target: str,
        name: str | None = None,
        branch: str | None = None,
    ) -> tuple[ProjectRecord, dict[str, Any]]:
        base = self.tasks._workspace_base(workspace_id)
        try:
            result = clone_repository(base, url=url, target=target, branch=branch)
        except GitError as exc:
            raise ProjectError(str(exc)) from exc
        destination = Path(str(result["root"])).resolve()
        existing = self.store.find_by_root(workspace_id, str(destination))
        if existing is not None:
            raise ProjectConflict("a project already exists for this root path")
        project = self.store.create_project(
            workspace_id=workspace_id,
            user_id=user_id,
            name=name.strip() if name and name.strip() else destination.name,
            root_path=str(destination),
            description="",
            repo_url=str(result.get("url") or url),
            default_branch=str(result.get("branch") or branch or ""),
            project_id=project_id_for(workspace_id, destination),
        )
        return project, result

    def update_project(
        self,
        project_id: str,
        *,
        workspace_id: str,
        name: str | None = None,
        description: str | None = None,
        default_branch: str | None = None,
    ) -> ProjectRecord:
        if self._find_stored(project_id, workspace_id) is None:
            raise ProjectNotFound(f"project not found: {project_id}")
        return self.store.update_project(
            project_id,
            workspace_id=workspace_id,
            name=name,
            description=description,
            default_branch=default_branch,
        )

    def set_archived(self, project_id: str, *, workspace_id: str, archived: bool) -> ProjectRecord:
        legacy = self._find_stored(project_id, workspace_id)
        if legacy is not None:
            return self.store.set_status(
                project_id, workspace_id=workspace_id, status="archived" if archived else "active"
            )
        record = self.get_project(project_id, workspace_id=workspace_id)
        promoted = self.store.create_project(
            workspace_id=workspace_id,
            user_id=record.user_id,
            name=record.name,
            root_path=record.root_path,
            project_id=record.project_id,
        )
        if archived:
            return self.store.set_status(
                promoted.project_id, workspace_id=workspace_id, status="archived"
            )
        return promoted

    def delete_project(self, project_id: str, *, workspace_id: str) -> ProjectRecord:
        if self._find_stored(project_id, workspace_id) is not None:
            return self.store.delete_project(project_id, workspace_id=workspace_id)
        record = self.get_project(project_id, workspace_id=workspace_id)
        return record

    def overview(self, project_id: str, *, workspace_id: str, user_id: str) -> dict[str, Any]:
        project = self.get_project(project_id, workspace_id=workspace_id)
        root = Path(project.root_path)
        try:
            profile = self.tasks._profile(root).as_dict()
        except (ValueError, OSError):
            profile = {}
        tasks = [
            task.as_dict()
            for task in self.tasks.list_tasks(limit=500, workspace_id=workspace_id)
            if task.project_root == project.root_path
        ]
        memory_entries = self.memory.list_entries(
            workspace_id=workspace_id,
            user_id=user_id,
            project_root=root,
            limit=50,
        )
        try:
            workflows = [
                workflow.as_dict()
                for workflow in self.workflows.list_workflows(workspace_id=workspace_id, limit=200)
                if workflow.project_root == project.root_path
            ]
        except WorkflowError:
            workflows = []
        activity = [
            event
            for event in self.auth.audit_events(workspace_id, limit=200)
            if event.get("target") in {project.project_id, project.root_path}
            or str(event.get("action", "")).startswith("project.")
            or (
                isinstance(event.get("metadata"), dict)
                and event["metadata"].get("project_root") == project.root_path
            )
        ][:50]
        return {
            "project": project.as_dict(),
            "profile": profile,
            "tasks": {"count": len(tasks), "items": tasks[-20:]},
            "memory": {
                "stats": self.memory.stats(
                    workspace_id=workspace_id, user_id=user_id, project_root=root
                ),
                "items": [entry.as_dict() for entry in memory_entries],
            },
            "workflows": {"count": len(workflows), "items": workflows[:20]},
            "activity": activity,
            "files_preserved": True,
        }
