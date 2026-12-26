"""Workspace-scoped project lifecycle, import, settings, and overview APIs."""

from __future__ import annotations

from typing import Any, NoReturn

from fastapi import APIRouter, Request
from pydantic import BaseModel, ConfigDict, Field

from ops.auth.service import Session
from ops.gateway.errors import OpenAIHTTPError
from ops.gateway.state import GatewayState
from ops.gateway.studio import _session, _state
from ops.gateway.workspace_routes import _scope
from ops.project.store import ProjectConflict, ProjectError, ProjectNotFound

router = APIRouter()


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ProjectCreate(StrictModel):
    name: str = Field(min_length=1, max_length=160)
    root: str | None = Field(default=None, max_length=1024)
    description: str = Field(default="", max_length=4000)


class ProjectImport(StrictModel):
    url: str = Field(min_length=1, max_length=2048)
    target: str = Field(min_length=1, max_length=1024)
    name: str | None = Field(default=None, max_length=160)
    branch: str | None = Field(default=None, max_length=200)


class ProjectUpdate(StrictModel):
    name: str | None = Field(default=None, min_length=1, max_length=160)
    description: str | None = Field(default=None, max_length=4000)
    default_branch: str | None = Field(default=None, max_length=200)


def _read_scope(state: GatewayState, request: Request) -> tuple[Session | None, str]:
    session = _session(state, request)
    workspace_id = session.user.workspace_id if session else state.auth.default_workspace_id()
    return session, workspace_id


def _actor(session: Session | None) -> str | None:
    return session.user.id if session else None


def _raise_project(exc: ProjectError) -> NoReturn:
    if isinstance(exc, ProjectNotFound):
        raise OpenAIHTTPError(404, str(exc), code="not_found") from exc
    if isinstance(exc, ProjectConflict):
        raise OpenAIHTTPError(409, str(exc), code="project_conflict") from exc
    raise OpenAIHTTPError(422, str(exc), code="invalid_project") from exc


@router.get("/v1/ops/projects")
async def list_projects(
    request: Request,
    include_archived: bool = False,
    limit: int = 200,
) -> dict[str, Any]:
    state = _state(request)
    _, workspace_id = _read_scope(state, request)
    projects = state.projects.list_projects(
        workspace_id, include_archived=include_archived, limit=max(1, min(limit, 500))
    )
    return {
        "workspace_id": workspace_id,
        "count": len(projects),
        "projects": [project.as_dict() for project in projects],
    }


@router.post("/v1/ops/projects")
async def create_project(request: Request, payload: ProjectCreate) -> dict[str, Any]:
    state = _state(request)
    session, workspace_id = _scope(state, request)
    try:
        project = state.projects.create_project(
            workspace_id=workspace_id,
            user_id=_actor(session),
            name=payload.name,
            root=payload.root,
            description=payload.description,
        )
    except ProjectError as exc:
        _raise_project(exc)
    state.auth.record_audit(
        workspace_id,
        _actor(session),
        "project.create",
        target=project.project_id,
        metadata={"name": project.name, "project_root": project.root_path},
    )
    return {"project": project.as_dict()}


@router.post("/v1/ops/projects/import")
async def import_project(request: Request, payload: ProjectImport) -> dict[str, Any]:
    state = _state(request)
    session, workspace_id = _scope(state, request)
    try:
        project, result = state.projects.import_repository(
            workspace_id=workspace_id,
            user_id=_actor(session),
            url=payload.url,
            target=payload.target,
            name=payload.name,
            branch=payload.branch,
        )
    except ProjectError as exc:
        _raise_project(exc)
    state.auth.record_audit(
        workspace_id,
        _actor(session),
        "project.import",
        target=project.project_id,
        metadata={
            "name": project.name,
            "project_root": project.root_path,
            "repo_url": project.repo_url,
            "default_branch": project.default_branch,
        },
    )
    return {"project": project.as_dict(), "import": result}


@router.get("/v1/ops/projects/{project_id}")
async def get_project(request: Request, project_id: str) -> dict[str, Any]:
    state = _state(request)
    _, workspace_id = _read_scope(state, request)
    try:
        project = state.projects.get_project(project_id, workspace_id=workspace_id)
    except ProjectError as exc:
        _raise_project(exc)
    return {"project": project.as_dict()}


@router.get("/v1/ops/projects/{project_id}/overview")
async def project_overview(request: Request, project_id: str) -> dict[str, Any]:
    state = _state(request)
    session, workspace_id = _read_scope(state, request)
    user_id = session.user.id if session else "local"
    try:
        return state.projects.overview(project_id, workspace_id=workspace_id, user_id=user_id)
    except ProjectError as exc:
        _raise_project(exc)


@router.patch("/v1/ops/projects/{project_id}")
async def update_project(
    request: Request, project_id: str, payload: ProjectUpdate
) -> dict[str, Any]:
    state = _state(request)
    session, workspace_id = _scope(state, request)
    try:
        project = state.projects.update_project(
            project_id,
            workspace_id=workspace_id,
            name=payload.name,
            description=payload.description,
            default_branch=payload.default_branch,
        )
    except ProjectError as exc:
        _raise_project(exc)
    state.auth.record_audit(
        workspace_id,
        _actor(session),
        "project.update",
        target=project.project_id,
        metadata={"name": project.name, "project_root": project.root_path},
    )
    return {"project": project.as_dict()}


@router.post("/v1/ops/projects/{project_id}/archive")
async def archive_project(request: Request, project_id: str) -> dict[str, Any]:
    state = _state(request)
    session, workspace_id = _scope(state, request)
    try:
        project = state.projects.set_archived(project_id, workspace_id=workspace_id, archived=True)
    except ProjectError as exc:
        _raise_project(exc)
    state.auth.record_audit(
        workspace_id,
        _actor(session),
        "project.archive",
        target=project.project_id,
        metadata={"project_root": project.root_path},
    )
    return {"project": project.as_dict()}


@router.post("/v1/ops/projects/{project_id}/restore")
async def restore_project(request: Request, project_id: str) -> dict[str, Any]:
    state = _state(request)
    session, workspace_id = _scope(state, request)
    try:
        project = state.projects.set_archived(project_id, workspace_id=workspace_id, archived=False)
    except ProjectError as exc:
        _raise_project(exc)
    state.auth.record_audit(
        workspace_id,
        _actor(session),
        "project.restore",
        target=project.project_id,
        metadata={"project_root": project.root_path},
    )
    return {"project": project.as_dict()}


@router.delete("/v1/ops/projects/{project_id}")
async def delete_project(request: Request, project_id: str) -> dict[str, Any]:
    state = _state(request)
    session, workspace_id = _scope(state, request, role="admin")
    try:
        project = state.projects.delete_project(project_id, workspace_id=workspace_id)
    except ProjectError as exc:
        _raise_project(exc)
    state.auth.record_audit(
        workspace_id,
        _actor(session),
        "project.delete",
        target=project.project_id,
        metadata={
            "name": project.name,
            "project_root": project.root_path,
            "files_preserved": True,
        },
    )
    return {"project_id": project.project_id, "deleted": True, "files_preserved": True}
