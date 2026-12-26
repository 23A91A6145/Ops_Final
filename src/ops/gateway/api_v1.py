"""Typed /api/v1 façade delegating to existing OPS application services."""

from __future__ import annotations

import base64
import hashlib
import json
import time
import uuid
from collections.abc import Awaitable, Callable, Iterable
from dataclasses import asdict
from typing import Any, cast

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from ops.agents.approvals import ApprovalConflict, ApprovalError, ApprovalNotFound
from ops.data.ownership import DEFAULT_WORKSPACE_ID
from ops.gateway.errors import OpenAIHTTPError
from ops.gateway.idempotency import IdempotencyConflict
from ops.gateway.routes import _capacities
from ops.gateway.state import GatewayState
from ops.gateway.studio import (
    _require_csrf,
    _require_role,
    _session,
    auth_session,
    auth_status,
    studio_settings,
)
from ops.project.store import ProjectConflict, ProjectError, ProjectNotFound
from ops.providers.capabilities import declared_model_capabilities, provider_capabilities
from ops.tasks.api import TaskCreate


class ApiV1Error(Exception):
    def __init__(self, status: int, detail: str, *, code: str) -> None:
        super().__init__(detail)
        self.status = status
        self.detail = detail
        self.code = code


async def api_v1_error_handler(request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, ApiV1Error)
    titles = {
        400: "Bad Request",
        401: "Unauthorized",
        403: "Forbidden",
        404: "Not Found",
        409: "Conflict",
        422: "Unprocessable Entity",
    }
    return JSONResponse(
        {
            "type": f"https://ops.local/problems/{exc.code}",
            "title": titles.get(exc.status, "Error"),
            "status": exc.status,
            "detail": exc.detail,
            "trace_id": request.headers.get("x-request-id") or str(uuid.uuid4()),
        },
        status_code=exc.status,
    )


class V1Model(BaseModel):
    model_config = ConfigDict(extra="allow")


class Page[T](V1Model):
    items: list[T]
    next_cursor: str | None = None
    limit: int
    total: int


class UserRef(V1Model):
    id: str
    email: str
    role: str
    workspace_id: str


class WorkspaceItem(V1Model):
    id: str
    name: str
    role: str | None = None


class ProjectItem(V1Model):
    id: str
    name: str
    root_path: str
    workspace_id: str
    description: str = ""
    status: str = "active"
    repo_url: str = ""
    default_branch: str = ""
    created_at: str = ""
    updated_at: str = ""


class ProjectCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=160)
    root: str | None = Field(default=None, max_length=1024)
    description: str = Field(default="", max_length=4000)


class ProjectUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1, max_length=160)
    description: str | None = Field(default=None, max_length=4000)
    default_branch: str | None = Field(default=None, max_length=200)


class ProjectImportRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    url: str = Field(min_length=1, max_length=2048)
    target: str = Field(min_length=1, max_length=1024)
    name: str | None = Field(default=None, max_length=160)
    branch: str | None = Field(default=None, max_length=200)


class ConversationItem(V1Model):
    id: str
    title: str
    project_id: str | None = None
    workspace_id: str
    created_at: str


class MessageItem(V1Model):
    id: str
    conversation_id: str
    role: str
    content_redacted: str
    created_at: str


class RunItem(V1Model):
    task_id: str
    text: str
    status: str
    workspace_id: str
    created_at: str


class CheckpointItem(V1Model):
    checkpoint_id: str
    session_id: str
    run_id: str
    state: str
    workspace_id: str
    created_at: str


class ApprovalItem(V1Model):
    id: str
    action: str
    state: str
    workspace_id: str
    at: str
    session_id: str = ""
    run_id: str = ""
    step_index: int = -1
    risk: str = "high"
    summary: str = ""
    diff: str = ""
    diff_sha256: str = ""
    files: list[str] = Field(default_factory=list)
    requested_at: str = ""
    requested_by: str | None = None
    decided_at: str | None = None
    decided_by: str | None = None
    note: str = ""


class ProviderItem(V1Model):
    id: str
    kind: str
    enabled: bool
    free: bool
    model_count: int
    capabilities: dict[str, bool] = Field(default_factory=dict)


class ModelItem(V1Model):
    id: str
    provider: str
    context_window: int | None = None
    tools: bool = False
    free: bool = False
    price_in: float | None = None
    price_out: float | None = None
    capabilities: dict[str, bool] = Field(default_factory=dict)


class DecisionItem(V1Model):
    id: str
    selected: str | None = None
    reason: str
    timestamp: str


class UsageItem(V1Model):
    provider: str
    model: str


class MemoryItem(V1Model):
    name: str
    content: str
    session_id: str


class AuditItem(V1Model):
    id: str
    action: str
    workspace_id: str
    created_at: float


router = APIRouter(prefix="/api/v1")

_MAX_LIMIT = 200
_DEFAULT_LIMIT = 20


def _state(request: Request) -> GatewayState:
    return cast(GatewayState, request.app.state.gateway)


def _error(status: int, detail: str, *, code: str) -> ApiV1Error:
    return ApiV1Error(status, detail, code=code)


def _workspace(request: Request) -> str:
    state = _state(request)
    session = _session(state, request, required=False)
    if state.config.auth.enabled and session is None:
        raise _error(401, "local sign-in required", code="unauthorized")
    current = session.user.workspace_id if session else None
    requested = request.query_params.get("workspace_id")
    if requested:
        if current and requested != current:
            raise _error(403, "cross-workspace access is not allowed", code="forbidden")
        return requested
    return current or DEFAULT_WORKSPACE_ID


def _int_param(request: Request, name: str, default: int) -> int:
    raw = request.query_params.get(name)
    if raw is None:
        return default
    try:
        return int(raw)
    except ValueError as exc:
        raise _error(400, f"{name} must be an integer", code="invalid_query") from exc


def _encode_cursor(offset: int) -> str:
    payload = json.dumps({"o": offset}, separators=(",", ":")).encode("utf-8")
    return base64.urlsafe_b64encode(payload).decode("ascii").rstrip("=")


def _decode_cursor(cursor: str) -> int:
    try:
        padded = cursor + "=" * (-len(cursor) % 4)
        value = json.loads(base64.urlsafe_b64decode(padded).decode("utf-8"))
        offset = int(value["o"])
    except (KeyError, TypeError, ValueError, UnicodeDecodeError) as exc:
        raise _error(400, "invalid cursor", code="invalid_cursor") from exc
    if offset < 0:
        raise _error(400, "invalid cursor", code="invalid_cursor")
    return offset


def _page(
    request: Request,
    rows: Iterable[dict[str, Any]],
    *,
    allowed_sorts: tuple[str, ...],
    default_sort: str,
) -> dict[str, Any]:
    limit = max(1, min(_int_param(request, "limit", _DEFAULT_LIMIT), _MAX_LIMIT))
    cursor = request.query_params.get("cursor")
    offset = _decode_cursor(cursor) if cursor else 0
    sort = request.query_params.get("sort") or default_sort
    if sort not in allowed_sorts:
        raise _error(400, f"unsupported sort: {sort}", code="invalid_sort")
    order = request.query_params.get("order") or "desc"
    if order not in {"asc", "desc"}:
        raise _error(400, f"unsupported order: {order}", code="invalid_order")
    filtered = list(rows)
    filtered.sort(
        key=lambda item: (str(item.get(sort) or ""), str(item.get("id") or "")),
        reverse=order == "desc",
    )
    total = len(filtered)
    window = filtered[offset : offset + limit]
    next_offset = offset + limit
    return {
        "items": window,
        "next_cursor": _encode_cursor(next_offset) if next_offset < total else None,
        "limit": limit,
        "total": total,
    }


def _matches_query(item: dict[str, Any], query: str | None) -> bool:
    if not query:
        return True
    needle = query.lower()
    return any(needle in str(value).lower() for value in item.values())


def _project_id(workspace_id: str, root: str) -> str:
    digest = hashlib.sha256(f"{workspace_id}::{root}".encode()).hexdigest()
    return f"proj-{digest[:16]}"


async def _delegate(
    request: Request, handler: Callable[[Request], Awaitable[dict[str, Any]]]
) -> dict[str, Any]:
    try:
        return await handler(request)
    except OpenAIHTTPError as exc:
        code = exc.code or "api_error"
        if exc.status_code == 401:
            code = "unauthorized"
        elif exc.status_code == 403:
            code = "forbidden"
        elif exc.status_code == 404:
            code = "not_found"
        raise _error(exc.status_code, exc.message, code=code) from exc


async def _json_payload(request: Request) -> dict[str, Any]:
    try:
        payload = await request.json()
    except Exception as exc:
        raise _error(400, "request body must be valid JSON", code="invalid_json") from exc
    if not isinstance(payload, dict):
        raise _error(422, "request body must be a JSON object", code="invalid_request")
    return payload


def _validation_message(exc: ValidationError) -> str:
    errors = exc.errors()
    if not errors:
        return "request validation failed"
    first = errors[0]
    loc = ".".join(str(part) for part in first.get("loc", ()))
    message = str(first.get("msg") or "request validation failed")
    return f"{loc}: {message}" if loc else message


def _fingerprint(payload: Any) -> str:
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _idempotency_key(request: Request) -> str | None:
    raw = request.headers.get("Idempotency-Key")
    if raw is None:
        return None
    key = raw.strip()
    if not key or len(key) > 255:
        raise _error(
            400,
            "Idempotency-Key must be between 1 and 255 characters",
            code="invalid_idempotency_key",
        )
    return key


async def _idempotent(
    request: Request,
    state: GatewayState,
    workspace_id: str,
    fingerprint: str,
    operation: Callable[[], Awaitable[dict[str, Any]]],
    *,
    status_code: int,
) -> JSONResponse:
    key = _idempotency_key(request)
    if key is None:
        return JSONResponse(await operation(), status_code=status_code)
    scope = f"{workspace_id}:{request.method}:{request.url.path}"
    try:
        cached = state.idempotency.lookup(scope, key, fingerprint)
    except IdempotencyConflict as exc:
        raise _error(409, str(exc), code="idempotency_conflict") from exc
    if cached is not None:
        cached_status, cached_body = cached
        return JSONResponse(
            cached_body,
            status_code=cached_status,
            headers={"Idempotency-Replayed": "true"},
        )
    result = await operation()
    state.idempotency.save(scope, key, fingerprint, status_code, result)
    return JSONResponse(result, status_code=status_code)


@router.get("/auth/status")
async def api_auth_status(request: Request) -> dict[str, Any]:
    return await _delegate(request, auth_status)


@router.get("/auth/session")
async def api_auth_session(request: Request) -> dict[str, Any]:
    return await _delegate(request, auth_session)


@router.get("/settings")
async def api_settings(request: Request) -> dict[str, Any]:
    return await _delegate(request, studio_settings)


@router.get("/workspaces", response_model=Page[WorkspaceItem])
async def api_workspaces(request: Request) -> dict[str, Any]:
    state = _state(request)
    session = _session(state, request, required=False)
    if state.config.auth.enabled and session is None:
        raise _error(401, "local sign-in required", code="unauthorized")
    rows = state.auth.workspaces(session.user.id if session else None)
    return _page(
        request, rows, allowed_sorts=("id", "name", "created_at"), default_sort="created_at"
    )


@router.get("/projects", response_model=Page[ProjectItem])
async def api_projects(request: Request) -> dict[str, Any]:
    workspace_id = _workspace(request)
    include_archived = request.query_params.get("include_archived", "").lower() in {
        "1",
        "true",
        "yes",
    }
    projects = _state(request).projects.list_projects(
        workspace_id, include_archived=include_archived, limit=_MAX_LIMIT * 5
    )
    rows = [project.as_dict() for project in projects]
    query = request.query_params.get("q")
    rows = [row for row in rows if _matches_query(row, query)]
    return _page(
        request,
        rows,
        allowed_sorts=("id", "name", "created_at"),
        default_sort="created_at",
    )


@router.get("/projects/{project_id}", response_model=ProjectItem)
async def api_project(request: Request, project_id: str) -> dict[str, Any]:
    workspace_id = _workspace(request)
    try:
        project = _state(request).projects.get_project(project_id, workspace_id=workspace_id)
    except ProjectError as exc:
        raise _project_error(exc) from exc
    return project.as_dict()


def _project_error(exc: ProjectError) -> ApiV1Error:
    if isinstance(exc, ProjectNotFound):
        return _error(404, str(exc), code="not_found")
    if isinstance(exc, ProjectConflict):
        return _error(409, str(exc), code="project_conflict")
    return _error(422, str(exc), code="invalid_project")


def _project_actor(request: Request, state: GatewayState) -> tuple[Any, str]:
    workspace_id = _workspace(request)
    session = _session(state, request, required=False)
    _require_csrf(state, request, session)
    return session, workspace_id


@router.post("/projects", response_model=ProjectItem, status_code=201)
async def api_create_project(request: Request) -> JSONResponse:
    state = _state(request)
    session, workspace_id = _project_actor(request, state)
    if state.auth.has_users():
        _require_role(state, session, "developer")
    payload = await _json_payload(request)
    try:
        parsed = ProjectCreateRequest.model_validate(payload)
    except ValidationError as exc:
        raise _error(422, _validation_message(exc), code="invalid_project") from exc
    fingerprint = _fingerprint(parsed.model_dump(mode="json"))

    async def create() -> dict[str, Any]:
        try:
            project = state.projects.create_project(
                workspace_id=workspace_id,
                user_id=session.user.id if session else None,
                name=parsed.name,
                root=parsed.root,
                description=parsed.description,
            )
        except ProjectError as exc:
            raise _project_error(exc) from exc
        state.auth.record_audit(
            workspace_id,
            session.user.id if session else None,
            "project.create",
            target=project.project_id,
            metadata={"name": project.name, "project_root": project.root_path},
        )
        return project.as_dict()

    return await _idempotent(request, state, workspace_id, fingerprint, create, status_code=201)


@router.post("/projects/import", response_model=ProjectItem, status_code=201)
async def api_import_project(request: Request) -> JSONResponse:
    state = _state(request)
    session, workspace_id = _project_actor(request, state)
    if state.auth.has_users():
        _require_role(state, session, "developer")
    payload = await _json_payload(request)
    try:
        parsed = ProjectImportRequest.model_validate(payload)
    except ValidationError as exc:
        raise _error(422, _validation_message(exc), code="invalid_project") from exc
    fingerprint = _fingerprint(parsed.model_dump(mode="json"))

    async def import_repo() -> dict[str, Any]:
        try:
            project, _ = state.projects.import_repository(
                workspace_id=workspace_id,
                user_id=session.user.id if session else None,
                url=parsed.url,
                target=parsed.target,
                name=parsed.name,
                branch=parsed.branch,
            )
        except ProjectError as exc:
            raise _project_error(exc) from exc
        state.auth.record_audit(
            workspace_id,
            session.user.id if session else None,
            "project.import",
            target=project.project_id,
            metadata={
                "name": project.name,
                "project_root": project.root_path,
                "repo_url": project.repo_url,
                "default_branch": project.default_branch,
            },
        )
        return project.as_dict()

    return await _idempotent(
        request, state, workspace_id, fingerprint, import_repo, status_code=201
    )


@router.patch("/projects/{project_id}", response_model=ProjectItem)
async def api_update_project(request: Request, project_id: str) -> JSONResponse:
    state = _state(request)
    session, workspace_id = _project_actor(request, state)
    if state.auth.has_users():
        _require_role(state, session, "developer")
    payload = await _json_payload(request)
    try:
        parsed = ProjectUpdateRequest.model_validate(payload)
    except ValidationError as exc:
        raise _error(422, _validation_message(exc), code="invalid_project") from exc
    fingerprint = _fingerprint(parsed.model_dump(mode="json"))

    async def update() -> dict[str, Any]:
        try:
            project = state.projects.update_project(
                project_id,
                workspace_id=workspace_id,
                name=parsed.name,
                description=parsed.description,
                default_branch=parsed.default_branch,
            )
        except ProjectError as exc:
            raise _project_error(exc) from exc
        state.auth.record_audit(
            workspace_id,
            session.user.id if session else None,
            "project.update",
            target=project.project_id,
            metadata={"name": project.name, "project_root": project.root_path},
        )
        return project.as_dict()

    return await _idempotent(request, state, workspace_id, fingerprint, update, status_code=200)


@router.post("/projects/{project_id}/archive", response_model=ProjectItem)
async def api_archive_project(request: Request, project_id: str) -> JSONResponse:
    return await _project_status_change(request, project_id, archived=True)


@router.post("/projects/{project_id}/restore", response_model=ProjectItem)
async def api_restore_project(request: Request, project_id: str) -> JSONResponse:
    return await _project_status_change(request, project_id, archived=False)


async def _project_status_change(
    request: Request, project_id: str, *, archived: bool
) -> JSONResponse:
    state = _state(request)
    session, workspace_id = _project_actor(request, state)
    if state.auth.has_users():
        _require_role(state, session, "developer")
    fingerprint = _fingerprint({"project_id": project_id, "archived": archived})

    async def change() -> dict[str, Any]:
        try:
            project = state.projects.set_archived(
                project_id, workspace_id=workspace_id, archived=archived
            )
        except ProjectError as exc:
            raise _project_error(exc) from exc
        state.auth.record_audit(
            workspace_id,
            session.user.id if session else None,
            "project.archive" if archived else "project.restore",
            target=project.project_id,
            metadata={"project_root": project.root_path},
        )
        return project.as_dict()

    return await _idempotent(request, state, workspace_id, fingerprint, change, status_code=200)


@router.delete("/projects/{project_id}")
async def api_delete_project(request: Request, project_id: str) -> JSONResponse:
    state = _state(request)
    session, workspace_id = _project_actor(request, state)
    if state.auth.has_users():
        _require_role(state, session, "admin")
    fingerprint = _fingerprint({"project_id": project_id, "delete": True})

    async def remove() -> dict[str, Any]:
        try:
            project = state.projects.delete_project(project_id, workspace_id=workspace_id)
        except ProjectError as exc:
            raise _project_error(exc) from exc
        state.auth.record_audit(
            workspace_id,
            session.user.id if session else None,
            "project.delete",
            target=project.project_id,
            metadata={
                "name": project.name,
                "project_root": project.root_path,
                "files_preserved": True,
            },
        )
        return {
            "project_id": project.project_id,
            "deleted": True,
            "files_preserved": True,
        }

    return await _idempotent(request, state, workspace_id, fingerprint, remove, status_code=200)


@router.get("/conversations", response_model=Page[ConversationItem])
async def api_conversations(request: Request) -> dict[str, Any]:
    workspace_id = _workspace(request)
    tasks = _state(request).tasks.list_tasks(limit=_MAX_LIMIT * 5, workspace_id=workspace_id)
    rows = [
        {
            "id": task.task_id,
            "title": task.text[:120],
            "project_id": _project_id(workspace_id, task.project_root),
            "workspace_id": workspace_id,
            "created_at": task.created_at,
        }
        for task in tasks
    ]
    query = request.query_params.get("q")
    return _page(
        request,
        [row for row in rows if _matches_query(row, query)],
        allowed_sorts=("id", "title", "created_at"),
        default_sort="created_at",
    )


@router.get("/conversations/{conversation_id}/messages", response_model=Page[MessageItem])
async def api_messages(request: Request, conversation_id: str) -> dict[str, Any]:
    workspace_id = _workspace(request)
    try:
        task = _state(request).tasks.get(conversation_id)
    except KeyError as exc:
        raise _error(404, "conversation not found", code="not_found") from exc
    if task.workspace_id != workspace_id:
        raise _error(404, "conversation not found", code="not_found")
    rows = [
        {
            "id": f"{task.task_id}-user",
            "conversation_id": task.task_id,
            "role": "user",
            "content_redacted": task.text,
            "created_at": task.created_at,
        }
    ]
    return _page(
        request,
        rows,
        allowed_sorts=("id", "role", "created_at"),
        default_sort="created_at",
    )


@router.get("/runs", response_model=Page[RunItem])
async def api_runs(request: Request) -> dict[str, Any]:
    workspace_id = _workspace(request)
    tasks = _state(request).tasks.list_tasks(limit=_MAX_LIMIT * 5, workspace_id=workspace_id)
    rows = [task.as_dict() for task in tasks]
    status = request.query_params.get("status")
    if status:
        rows = [row for row in rows if row.get("status") == status]
    query = request.query_params.get("q")
    rows = [row for row in rows if _matches_query(row, query)]
    return _page(
        request,
        rows,
        allowed_sorts=("task_id", "status", "created_at"),
        default_sort="created_at",
    )


@router.get("/runs/{run_id}", response_model=RunItem)
async def api_run(request: Request, run_id: str) -> dict[str, Any]:
    workspace_id = _workspace(request)
    try:
        task = _state(request).tasks.get(run_id)
    except KeyError as exc:
        raise _error(404, "run not found", code="not_found") from exc
    if task.workspace_id != workspace_id:
        raise _error(404, "run not found", code="not_found")
    return task.as_dict()


@router.get("/checkpoints", response_model=Page[CheckpointItem])
async def api_checkpoints(request: Request) -> dict[str, Any]:
    workspace_id = _workspace(request)
    session_id = request.query_params.get("session_id")
    checkpoints = _state(request).checkpoints.list(
        session_id, limit=_MAX_LIMIT * 5, workspace_id=workspace_id
    )
    rows = [checkpoint.as_dict() for checkpoint in checkpoints]
    return _page(
        request,
        rows,
        allowed_sorts=("checkpoint_id", "session_id", "created_at"),
        default_sort="created_at",
    )


@router.get("/memory/{session_id}", response_model=Page[MemoryItem])
async def api_memory(request: Request, session_id: str) -> dict[str, Any]:
    workspace_id = _workspace(request)
    state = _state(request)
    owned = state.checkpoints.list(session_id, limit=1, workspace_id=workspace_id)
    if not owned:
        tasks = state.tasks.list_tasks(limit=1, workspace_id=workspace_id)
        if not any(task.task_id == session_id for task in tasks):
            raise _error(404, "memory session not found", code="not_found")
    files = state.memory_store.show(session_id, workspace_id=workspace_id)
    rows = [
        {"name": name, "content": content, "session_id": session_id, "id": name}
        for name, content in files.items()
    ]
    return _page(request, rows, allowed_sorts=("name", "id"), default_sort="name")


@router.get("/approvals", response_model=Page[ApprovalItem])
async def api_approvals(request: Request) -> dict[str, Any]:
    workspace_id = _workspace(request)
    state = _state(request)
    session_id = request.query_params.get("session_id")
    state_filter = request.query_params.get("state")
    records = state.approvals.list(
        session_id,
        state=state_filter,
        workspace_id=workspace_id,
        limit=_MAX_LIMIT * 5,
    )
    rows = [record.as_dict() for record in records]
    # Keep legacy Studio action approvals visible for older workspaces.
    for event in state.studio_actions:
        if event.get("workspace_id") != workspace_id or "approve" not in str(
            event.get("action", "")
        ):
            continue
        rows.append(
            {
                "id": hashlib.sha256(
                    f"{event.get('at', '')}:{event.get('action', '')}:{workspace_id}".encode()
                ).hexdigest()[:16],
                "action": str(event.get("action", "")),
                "state": "recorded",
                "workspace_id": workspace_id,
                "at": str(event.get("at", "")),
                "session_id": str(event.get("session_id") or ""),
            }
        )
    return _page(request, rows, allowed_sorts=("id", "action", "at"), default_sort="at")


@router.get("/providers", response_model=Page[ProviderItem])
async def api_providers(request: Request) -> dict[str, Any]:
    _workspace(request)
    state = _state(request)
    models = state.catalog.list_models()
    rows: list[dict[str, Any]] = []
    for provider, config in state.config.providers.items():
        rows.append(
            {
                "id": provider,
                "kind": config.kind,
                "enabled": bool(config.enabled),
                "free": bool(config.free),
                "model_count": sum(1 for model in models if model.provider == provider),
                "capabilities": provider_capabilities(config),
            }
        )
    return _page(request, rows, allowed_sorts=("id", "kind"), default_sort="id")


@router.get("/models", response_model=Page[ModelItem])
async def api_models(request: Request) -> dict[str, Any]:
    _workspace(request)
    state = _state(request)
    merged: dict[str, dict[str, Any]] = {}
    for model in state.catalog.list_models():
        row = model.model_dump()
        row["capabilities"] = declared_model_capabilities(
            state.config.providers.get(model.provider), model
        )
        merged[model.id] = row
    for model in state.registry.models():
        if model.id not in merged:
            row = model.model_dump()
            row["capabilities"] = declared_model_capabilities(
                state.config.providers.get(model.provider), model
            )
            merged[model.id] = row
    rows = list(merged.values())
    provider = request.query_params.get("provider")
    if provider:
        rows = [row for row in rows if row.get("provider") == provider]
    query = request.query_params.get("q")
    rows = [row for row in rows if _matches_query(row, query)]
    return _page(request, rows, allowed_sorts=("id", "provider"), default_sort="id")


@router.get("/routing-decisions", response_model=Page[DecisionItem])
async def api_decisions(request: Request) -> dict[str, Any]:
    workspace_id = _workspace(request)
    state = _state(request)
    sessions = {
        checkpoint.session_id
        for checkpoint in state.checkpoints.list(limit=_MAX_LIMIT * 5, workspace_id=workspace_id)
    }
    rows = []
    for entry in state.decisions.all(limit=_MAX_LIMIT * 5, workspace_id=workspace_id):
        selected = entry.get("selected")
        rows.append(
            {
                "id": str(entry.get("request_id") or uuid.uuid4().hex),
                "selected": selected.get("model") if isinstance(selected, dict) else None,
                "reason": str(entry.get("reason") or ""),
                "timestamp": str(entry.get("timestamp") or ""),
                "session_id": entry.get("session_id"),
            }
        )
    rows = [row for row in rows if row.get("session_id") in sessions]
    session_id = request.query_params.get("session_id")
    if session_id:
        rows = [row for row in rows if row.get("session_id") == session_id]
    return _page(request, rows, allowed_sorts=("id", "timestamp"), default_sort="timestamp")


@router.get("/usage", response_model=Page[UsageItem])
async def api_usage(request: Request) -> dict[str, Any]:
    _workspace(request)
    state = _state(request)
    rows = [asdict(item) for item in _capacities(state, now=time.time())]
    provider = request.query_params.get("provider")
    if provider:
        rows = [row for row in rows if row.get("provider") == provider]
    return _page(request, rows, allowed_sorts=("provider", "model"), default_sort="model")


@router.get("/audit", response_model=Page[AuditItem])
async def api_audit(request: Request) -> dict[str, Any]:
    state = _state(request)
    session = _session(state, request)
    _require_role(state, session, "admin")
    workspace_id = _workspace(request)
    rows = state.auth.audit_events(workspace_id, limit=_MAX_LIMIT * 5)
    for row in rows:
        row["id"] = str(row.get("id") or uuid.uuid4().hex)
    return _page(
        request, rows, allowed_sorts=("id", "action", "created_at"), default_sort="created_at"
    )


@router.post("/runs", response_model=RunItem, status_code=201)
async def api_create_run(request: Request) -> JSONResponse:
    workspace_id = _workspace(request)
    state = _state(request)
    session = _session(state, request, required=False)
    _require_csrf(state, request, session)
    if state.auth.has_users():
        _require_role(state, session, "developer")
    payload = await _json_payload(request)
    try:
        task_payload = TaskCreate.model_validate(payload)
    except ValidationError as exc:
        raise _error(422, _validation_message(exc), code="invalid_run") from exc
    fingerprint = _fingerprint(task_payload.model_dump(mode="json"))

    async def create() -> dict[str, Any]:
        try:
            task = state.tasks.submit(
                task_payload,
                user_id=session.user.id if session else None,
                workspace_id=workspace_id,
            )
        except (ValueError, OSError) as exc:
            raise _error(422, str(exc), code="invalid_run") from exc
        return task.as_dict()

    return await _idempotent(request, state, workspace_id, fingerprint, create, status_code=201)


@router.post("/approvals/{approval_id}/decision", response_model=ApprovalItem)
async def api_decide_approval(request: Request, approval_id: str) -> JSONResponse:
    workspace_id = _workspace(request)
    state = _state(request)
    session = _session(state, request, required=False)
    _require_csrf(state, request, session)
    if state.auth.has_users():
        _require_role(state, session, "developer")
    payload = await _json_payload(request)
    raw_decision = payload.get("decision")
    if not isinstance(raw_decision, str) or not raw_decision.strip():
        raise _error(422, "decision is required", code="invalid_decision")
    raw_note = payload.get("note", "")
    if not isinstance(raw_note, str):
        raise _error(422, "note must be a string", code="invalid_decision")
    decision = raw_decision.strip()
    note = raw_note
    fingerprint = _fingerprint({"decision": decision, "note": note})

    async def decide() -> dict[str, Any]:
        try:
            record = state.approvals.decide(
                approval_id,
                decision,
                actor=session.user.email if session else "local",
                note=note,
                workspace_id=workspace_id,
            )
        except ApprovalNotFound as exc:
            raise _error(404, str(exc), code="not_found") from exc
        except ApprovalConflict as exc:
            raise _error(409, str(exc), code="approval_conflict") from exc
        except ApprovalError as exc:
            raise _error(422, str(exc), code="invalid_decision") from exc
        return {
            **record.as_dict(),
            "resume_required": record.state in {"approved", "rejected"},
        }

    return await _idempotent(request, state, workspace_id, fingerprint, decide, status_code=200)
