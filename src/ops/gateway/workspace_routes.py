"""Authenticated workspace file, project, Git, terminal, and rollback APIs."""

from __future__ import annotations

import base64
import binascii
import uuid
from pathlib import Path
from typing import Any
from urllib.parse import quote, urlparse

from fastapi import APIRouter, Request
from fastapi.responses import Response
from pydantic import BaseModel, ConfigDict, Field

from ops.agents.base import AgentEvent, EventKind
from ops.agents.permissions import RuleAction
from ops.agents.git_tools import (
    GitError,
    GitWorkspace,
    clone_repository,
    remote_branches,
    validate_branch,
    validate_remote,
)
from ops.agents.workspace import (
    Workspace,
    WorkspaceChange,
    WorkspaceConflictError,
    WorkspaceError,
)
from ops.auth.service import Session
from ops.gateway.errors import OpenAIHTTPError
from ops.gateway.state import GatewayState
from ops.gateway.studio import _require_csrf, _require_role, _session, _state
from ops.project.profile import detect_project

router = APIRouter()


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class FileWrite(StrictModel):
    path: str = Field(min_length=1, max_length=1024)
    content: str = Field(max_length=1_000_000)
    root: str | None = None
    expected_sha256: str | None = Field(default=None, max_length=64)


class FileUpload(StrictModel):
    path: str = Field(min_length=1, max_length=1024)
    content_base64: str = Field(max_length=1_400_000)
    overwrite: bool = False
    root: str | None = None
    expected_sha256: str | None = Field(default=None, max_length=64)


class FileDelete(StrictModel):
    path: str = Field(min_length=1, max_length=1024)
    root: str | None = None
    expected_sha256: str = Field(min_length=1, max_length=64)


class SearchRequest(StrictModel):
    query: str = Field(min_length=1, max_length=500)
    path: str = "."
    root: str | None = None


class TerminalRequest(StrictModel):
    command: str = Field(min_length=1, max_length=4000)
    root: str | None = None


class RollbackRequest(StrictModel):
    change_id: str = Field(min_length=1, max_length=128)
    root: str | None = None
    confirm: bool = False


class CheckpointRewindRequest(StrictModel):
    checkpoint_id: str = Field(min_length=1, max_length=128)
    confirm: bool = False


class RollbackPreviewRequest(StrictModel):
    change_id: str = Field(min_length=1, max_length=128)
    root: str | None = None


class StageRequest(StrictModel):
    paths: list[str] = Field(min_length=1, max_length=200)
    root: str | None = None


class CommitRequest(StrictModel):
    message: str = Field(min_length=1, max_length=2000)
    root: str | None = None


class CloneRequest(StrictModel):
    url: str = Field(min_length=1, max_length=2048)
    target: str = Field(min_length=1, max_length=1024)
    branch: str | None = Field(default=None, max_length=200)
    root: str | None = None


class GitOperationRequest(StrictModel):
    operation: str = Field(min_length=1, max_length=40)
    remote: str = Field(default="origin", max_length=100)
    branch: str = Field(default="", max_length=200)
    approval_id: str | None = Field(default=None, max_length=128)
    root: str | None = None


def _workspace(state: GatewayState, root: str | None, workspace_id: str | None) -> Workspace:
    try:
        resolved = state.tasks.resolve_project_root(root or ".", workspace_id=workspace_id)
    except ValueError as exc:
        raise OpenAIHTTPError(400, str(exc), code="invalid_project_root") from exc
    try:
        return Workspace(resolved)
    except WorkspaceError as exc:
        raise OpenAIHTTPError(400, str(exc), code="invalid_workspace") from exc


def _guard(state: GatewayState, request: Request) -> str | None:
    session = _session(state, request)
    return session.user.workspace_id if session else None


def _scope(
    state: GatewayState,
    request: Request,
    *,
    csrf: bool = True,
    role: str = "developer",
) -> tuple[Session | None, str]:
    session = _session(state, request)
    if csrf:
        _require_csrf(state, request, session)
    _require_role(state, session, role)
    workspace_id = session.user.workspace_id if session else state.auth.default_workspace_id()
    return session, workspace_id


def _actor(session: Session | None) -> str | None:
    return session.user.id if session else None


def _git(
    state: GatewayState,
    root: str | None,
    workspace_id: str | None,
) -> tuple[GitWorkspace, Workspace]:
    workspace = _workspace(state, root, workspace_id)
    try:
        return GitWorkspace(workspace.root), workspace
    except GitError as exc:
        raise OpenAIHTTPError(400, str(exc), code="invalid_git_workspace") from exc


def _url_host(url: str) -> str:
    try:
        parsed = urlparse(url)
    except ValueError:
        return ""
    return parsed.hostname or parsed.scheme


@router.get("/v1/ops/workspace/root")
async def workspace_root(request: Request) -> dict[str, Any]:
    state = _state(request)
    workspace_id = _guard(state, request)
    root = state.tasks.resolve_project_root(".", workspace_id=workspace_id)
    return {"workspace_root": str(root), "exists": root.is_dir()}


@router.get("/v1/ops/workspace/project")
async def workspace_project(request: Request, root: str | None = None) -> dict[str, Any]:
    state = _state(request)
    workspace_id = _guard(state, request)
    workspace = _workspace(state, root, workspace_id)
    try:
        profile = state.tasks._profile(workspace.root)
    except (ValueError, OSError) as exc:
        raise OpenAIHTTPError(400, str(exc), code="invalid_project_profile") from exc
    try:
        git_status = GitWorkspace(workspace.root).status()
    except GitError as exc:
        git_status = {"repository": False, "root": str(workspace.root), "reason": str(exc)}
    return {
        "valid": True,
        "root": str(workspace.root),
        "languages": list(profile.languages),
        "frameworks": list(profile.frameworks),
        "ignore_files": list(profile.ignore_files),
        "profile": profile.as_dict(),
        "git": git_status,
    }


@router.get("/v1/ops/workspace/tree")
async def workspace_tree(
    request: Request,
    root: str | None = None,
    path: str = ".",
    depth: int = 2,
) -> dict[str, Any]:
    state = _state(request)
    workspace_id = _guard(state, request)
    workspace = _workspace(state, root, workspace_id)
    try:
        entries = workspace.tree(path, depth=max(1, min(4, depth)))
    except WorkspaceError as exc:
        raise OpenAIHTTPError(400, str(exc), code="invalid_path") from exc
    return {
        "root": str(workspace.root),
        "path": path,
        "entries": [entry.as_dict() for entry in entries],
    }


@router.get("/v1/ops/workspace/file")
async def workspace_file(
    request: Request,
    path: str,
    root: str | None = None,
) -> dict[str, Any]:
    state = _state(request)
    workspace_id = _guard(state, request)
    workspace = _workspace(state, root, workspace_id)
    try:
        return workspace.read(path)
    except WorkspaceError as exc:
        raise OpenAIHTTPError(400, str(exc), code="invalid_path") from exc


@router.get("/v1/ops/workspace/file/download")
async def workspace_download(
    request: Request,
    path: str,
    root: str | None = None,
) -> Response:
    state = _state(request)
    workspace_id = _guard(state, request)
    workspace = _workspace(state, root, workspace_id)
    try:
        relative, raw, digest = workspace.download(path)
    except WorkspaceError as exc:
        raise OpenAIHTTPError(400, str(exc), code="invalid_path") from exc
    filename = Path(relative).name
    fallback = filename.replace('"', "_").replace("\r", "_").replace("\n", "_")
    headers = {
        "Content-Disposition": (
            f"attachment; filename=\"{fallback}\"; filename*=UTF-8''{quote(filename)}"
        ),
        "Content-Length": str(len(raw)),
        "X-Content-SHA256": digest,
        "Cache-Control": "no-store",
    }
    return Response(content=raw, media_type="application/octet-stream", headers=headers)


@router.put("/v1/ops/workspace/file")
async def workspace_write(request: Request, payload: FileWrite) -> dict[str, Any]:
    state = _state(request)
    session, workspace_id = _scope(state, request)
    workspace = _workspace(state, payload.root, workspace_id)
    try:
        change = workspace.write(
            payload.path,
            payload.content,
            expected_sha256=payload.expected_sha256,
        )
    except WorkspaceConflictError as exc:
        raise OpenAIHTTPError(409, str(exc), code="workspace_conflict") from exc
    except WorkspaceError as exc:
        raise OpenAIHTTPError(400, str(exc), code="invalid_write") from exc
    return _record_file_change(
        state,
        workspace,
        workspace_id,
        _actor(session),
        change,
        action="workspace.file.write",
    )


@router.post("/v1/ops/workspace/file/upload")
async def workspace_upload(request: Request, payload: FileUpload) -> dict[str, Any]:
    state = _state(request)
    session, workspace_id = _scope(state, request)
    workspace = _workspace(state, payload.root, workspace_id)
    try:
        decoded = base64.b64decode(payload.content_base64, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise OpenAIHTTPError(
            400, "upload content is not valid base64", code="invalid_upload"
        ) from exc
    try:
        content = decoded.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise OpenAIHTTPError(
            400,
            "uploads must be UTF-8 text; binary files are download-only",
            code="invalid_upload",
        ) from exc
    expected = payload.expected_sha256
    if not payload.overwrite and expected is None:
        expected = ""
    try:
        change = workspace.write(payload.path, content, expected_sha256=expected)
    except WorkspaceConflictError as exc:
        raise OpenAIHTTPError(409, str(exc), code="workspace_conflict") from exc
    except WorkspaceError as exc:
        raise OpenAIHTTPError(400, str(exc), code="invalid_upload") from exc
    return _record_file_change(
        state,
        workspace,
        workspace_id,
        _actor(session),
        change,
        action="workspace.file.upload",
        metadata={"overwrite": payload.overwrite, "bytes": len(decoded)},
    )


@router.post("/v1/ops/workspace/file/delete")
async def workspace_delete(request: Request, payload: FileDelete) -> dict[str, Any]:
    state = _state(request)
    session, workspace_id = _scope(state, request)
    workspace = _workspace(state, payload.root, workspace_id)
    try:
        change = workspace.remove(
            payload.path,
            expected_sha256=payload.expected_sha256,
        )
    except WorkspaceConflictError as exc:
        raise OpenAIHTTPError(409, str(exc), code="workspace_conflict") from exc
    except WorkspaceError as exc:
        raise OpenAIHTTPError(400, str(exc), code="invalid_delete") from exc
    return _record_file_change(
        state,
        workspace,
        workspace_id,
        _actor(session),
        change,
        action="workspace.file.delete",
    )


def _record_file_change(
    state: GatewayState,
    workspace: Workspace,
    workspace_id: str,
    actor: str | None,
    change: WorkspaceChange,
    *,
    action: str,
    metadata: dict[str, Any] | None = None,
) -> dict[str, Any]:
    record = state.workspace_history.record(
        workspace_id=workspace_id,
        project_root=str(workspace.root),
        path=change.path,
        action=change.action,
        before_exists=change.before_exists,
        before_content=change.before_text,
        before_sha256=change.before_sha256,
        after_sha256=change.after_sha256,
        diff=change.diff,
        actor_id=actor,
    )
    state.auth.record_audit(
        workspace_id,
        actor,
        action,
        target=change.path,
        metadata={
            "change_id": record.change_id,
            "before_exists": change.before_exists,
            "after_sha256": change.after_sha256,
            **(metadata or {}),
        },
    )
    return change.as_dict() | {"change_id": record.change_id}


@router.post("/v1/ops/workspace/search")
async def workspace_search(request: Request, payload: SearchRequest) -> dict[str, Any]:
    state = _state(request)
    session = _session(state, request)
    _require_csrf(state, request, session)
    _require_role(state, session, "developer")
    workspace_id = session.user.workspace_id if session else state.auth.default_workspace_id()
    workspace = _workspace(state, payload.root, workspace_id)
    try:
        hits = workspace.search(payload.query, payload.path)
    except WorkspaceError as exc:
        raise OpenAIHTTPError(400, str(exc), code="invalid_search") from exc
    return {"query": payload.query, "hits": [hit.as_dict() for hit in hits]}


@router.get("/v1/ops/workspace/changes")
async def workspace_changes(
    request: Request,
    root: str | None = None,
    limit: int = 50,
    offset: int = 0,
    session_id: str | None = None,
    task_id: str | None = None,
    path: str | None = None,
    origin: str | None = None,
) -> dict[str, Any]:
    state = _state(request)
    workspace_id = _guard(state, request) or state.auth.default_workspace_id()
    workspace = _workspace(state, root, workspace_id)
    filters: dict[str, Any] = {
        "workspace_id": workspace_id,
        "project_root": str(workspace.root),
        "session_id": session_id,
        "task_id": task_id,
        "path": path,
        "origin": origin,
    }
    page_size = max(1, min(200, limit))
    page_offset = max(0, offset)
    records = state.workspace_history.list(
        **filters,
        limit=page_size,
        offset=page_offset,
    )
    return {
        "root": str(workspace.root),
        "changes": [item.as_dict() for item in records],
        "total": state.workspace_history.count(**filters),
        "limit": page_size,
        "offset": page_offset,
    }


@router.post("/v1/ops/workspace/rollback/preview")
async def workspace_rollback_preview(
    request: Request, payload: RollbackPreviewRequest
) -> dict[str, Any]:
    state = _state(request)
    session, workspace_id = _scope(state, request, role="developer")
    workspace = _workspace(state, payload.root, workspace_id)
    record = state.workspace_history.get(
        payload.change_id,
        workspace_id=workspace_id,
        project_root=str(workspace.root),
    )
    if record is None:
        raise OpenAIHTTPError(404, "workspace change not found", code="not_found")
    if record.rolled_back_at:
        raise OpenAIHTTPError(
            409, "workspace change is already rolled back", code="already_rolled_back"
        )
    try:
        current_exists, current_hash = workspace.sha256(record.path)
    except WorkspaceError as exc:
        raise OpenAIHTTPError(400, str(exc), code="invalid_rollback") from exc
    expected_exists = bool(record.after_sha256)
    if current_exists != expected_exists:
        reason = "missing" if expected_exists else "recreated"
    elif current_hash != record.after_sha256:
        reason = "modified"
    else:
        reason = "unchanged"
    diff = ""
    if reason == "unchanged":
        try:
            preview = (
                workspace.preview_write(record.path, record.before_content)
                if record.before_exists
                else workspace.preview_remove(record.path)
            )
            diff = preview.diff
        except WorkspaceError as exc:
            reason = "unavailable"
            diff = str(exc)
    return {
        "change_id": record.change_id,
        "path": record.path,
        "action": record.action,
        "origin": record.origin,
        "session_id": record.session_id,
        "task_id": record.task_id,
        "approval_id": record.approval_id,
        "before_exists": record.before_exists,
        "before_sha256": record.before_sha256,
        "expected_sha256": record.after_sha256,
        "current_exists": current_exists,
        "current_sha256": current_hash,
        "can_rollback": reason == "unchanged",
        "reason": reason,
        "diff": diff,
        "actor": _actor(session),
    }


@router.post("/v1/ops/workspace/rollback")
async def workspace_rollback(request: Request, payload: RollbackRequest) -> dict[str, Any]:
    state = _state(request)
    session, workspace_id = _scope(state, request)
    workspace = _workspace(state, payload.root, workspace_id)
    record = state.workspace_history.get(
        payload.change_id,
        workspace_id=workspace_id,
        project_root=str(workspace.root),
    )
    if record is None:
        raise OpenAIHTTPError(404, "workspace change not found", code="not_found")
    if record.rolled_back_at:
        raise OpenAIHTTPError(
            409,
            "workspace change is already rolled back",
            code="already_rolled_back",
        )
    if not payload.confirm:
        raise OpenAIHTTPError(
            409,
            "rollback requires explicit confirmation; preview the change first",
            code="confirmation_required",
        )
    try:
        current_exists, current_hash = workspace.sha256(record.path)
    except WorkspaceError as exc:
        raise OpenAIHTTPError(400, str(exc), code="invalid_rollback") from exc
    expected_exists = bool(record.after_sha256)
    if current_exists != expected_exists or current_hash != record.after_sha256:
        raise OpenAIHTTPError(
            409,
            "workspace changed since this save; rollback blocked to avoid overwriting newer edits",
            code="rollback_conflict",
        )
    try:
        if record.before_exists:
            restored = workspace.write(
                record.path, record.before_content, expected_sha256=record.after_sha256
            )
        else:
            restored = workspace.remove(record.path, expected_sha256=record.after_sha256)
    except WorkspaceError as exc:
        raise OpenAIHTTPError(400, str(exc), code="invalid_rollback") from exc
    actor = _actor(session)
    rollback_record = state.workspace_history.record(
        workspace_id=workspace_id,
        project_root=str(workspace.root),
        path=restored.path,
        action="rollback",
        before_exists=restored.before_exists,
        before_content=restored.before_text,
        before_sha256=restored.before_sha256,
        after_sha256=restored.after_sha256,
        diff=restored.diff,
        actor_id=actor,
        session_id=record.session_id or None,
        task_id=record.task_id or None,
        run_id=record.run_id or None,
        agent_id="workspace",
        approval_id=record.approval_id or None,
        origin="rollback",
    )
    state.workspace_history.mark_rolled_back(record.change_id, rollback_record.change_id)
    state.agent_events.record(
        AgentEvent(
            kind=EventKind.WORKSPACE_ROLLBACK.value,
            agent="workspace",
            session_id=record.session_id or "",
            step_index=0,
            message=f"Rolled back {record.path}",
            data={
                "change_id": record.change_id,
                "rollback_change_id": rollback_record.change_id,
                "path": record.path,
                "task_id": record.task_id,
                "approval_id": record.approval_id,
                "restored_file": record.before_exists,
            },
        ),
        workspace_id=workspace_id,
        user_id=actor,
    )
    state.auth.record_audit(
        workspace_id,
        actor,
        "workspace.rollback",
        target=record.path,
        metadata={
            "change_id": record.change_id,
            "rollback_change_id": rollback_record.change_id,
            "restored_file": record.before_exists,
            "after_sha256": restored.after_sha256,
        },
    )
    return {
        "rolled_back": True,
        "change_id": record.change_id,
        "rollback_change_id": rollback_record.change_id,
        "path": record.path,
        "diff": restored.diff,
        "current": restored.as_dict(),
    }


@router.post("/v1/ops/checkpoints/{session_id}/rewind")
async def checkpoint_rewind(
    request: Request, session_id: str, payload: CheckpointRewindRequest
) -> dict[str, Any]:
    state = _state(request)
    session, workspace_id = _scope(state, request)
    checkpoints = state.checkpoints.list(session_id, limit=200, workspace_id=workspace_id)
    checkpoint = next(
        (item for item in checkpoints if item.checkpoint_id == payload.checkpoint_id), None
    )
    if checkpoint is None:
        raise OpenAIHTTPError(404, "checkpoint not found for session", code="no_checkpoint")
    if not payload.confirm:
        raise OpenAIHTTPError(
            409,
            "rewind requires explicit confirmation",
            code="confirmation_required",
        )
    root = str(checkpoint.payload.get("project_root") or ".")
    workspace = _workspace(state, root, workspace_id)
    records = state.workspace_history.list(
        workspace_id=workspace_id,
        project_root=str(workspace.root),
        session_id=session_id,
        limit=200,
    )
    targets = [
        record
        for record in records
        if not record.rolled_back_at
        and record.origin != "rollback"
        and record.created_at > checkpoint.created_at
    ]
    try:
        for record in targets:
            current_exists, current_hash = workspace.sha256(record.path)
            expected_exists = bool(record.after_sha256)
            if current_exists != expected_exists or current_hash != record.after_sha256:
                raise OpenAIHTTPError(
                    409,
                    f"workspace changed since this save; rewind blocked at {record.path}",
                    code="rollback_conflict",
                )
    except WorkspaceError as exc:
        raise OpenAIHTTPError(400, str(exc), code="invalid_rewind") from exc
    actor = _actor(session)
    rolled_back: list[dict[str, Any]] = []
    for record in targets:
        try:
            if record.before_exists:
                restored = workspace.write(
                    record.path, record.before_content, expected_sha256=record.after_sha256
                )
            else:
                restored = workspace.remove(record.path, expected_sha256=record.after_sha256)
        except WorkspaceError as exc:
            raise OpenAIHTTPError(409, str(exc), code="rollback_conflict") from exc
        rewind_record = state.workspace_history.record(
            workspace_id=workspace_id,
            project_root=str(workspace.root),
            path=restored.path,
            action="rewind",
            before_exists=restored.before_exists,
            before_content=restored.before_text,
            before_sha256=restored.before_sha256,
            after_sha256=restored.after_sha256,
            diff=restored.diff,
            actor_id=actor,
            session_id=session_id,
            task_id=record.task_id or None,
            run_id=record.run_id or None,
            agent_id="checkpoint",
            approval_id=record.approval_id or None,
            origin="rollback",
        )
        state.workspace_history.mark_rolled_back(record.change_id, rewind_record.change_id)
        rolled_back.append(
            {
                "change_id": record.change_id,
                "rollback_change_id": rewind_record.change_id,
                "path": record.path,
                "diff": restored.diff,
            }
        )
    state.agent_events.record(
        AgentEvent(
            kind=EventKind.CHECKPOINT_REWOUND.value,
            agent="checkpoint",
            session_id=session_id,
            step_index=checkpoint.step_index,
            message=f"Rewound to checkpoint at step {checkpoint.step_index}",
            data={
                "checkpoint_id": checkpoint.checkpoint_id,
                "rolled_back": [item["change_id"] for item in rolled_back],
                "files": [item["path"] for item in rolled_back],
            },
        ),
        workspace_id=workspace_id,
        user_id=actor,
    )
    state.auth.record_audit(
        workspace_id,
        actor,
        "checkpoint.rewind",
        target=session_id,
        metadata={
            "checkpoint_id": checkpoint.checkpoint_id,
            "rolled_back": [item["change_id"] for item in rolled_back],
        },
    )
    return {
        "rewound": True,
        "session_id": session_id,
        "checkpoint_id": checkpoint.checkpoint_id,
        "step_index": checkpoint.step_index,
        "rolled_back": rolled_back,
    }


@router.post("/v1/ops/workspace/terminal")
async def workspace_terminal(request: Request, payload: TerminalRequest) -> dict[str, Any]:
    state = _state(request)
    session, workspace_id = _scope(state, request)
    workspace = _workspace(state, payload.root, workspace_id)
    decision = state.permission_policy.decide("shell", payload.command, mode="build")
    if decision.action is RuleAction.DENY:
        raise OpenAIHTTPError(
            403,
            f"command denied by permission rule: {decision.reason}",
            code="permission_denied",
        )
    if decision.action is RuleAction.ASK:
        raise OpenAIHTTPError(
            409,
            f"command requires approval ({decision.reason})",
            code="approval_required",
        )
    result = state.verifier.run(workspace.root, payload.command, check="terminal")
    executable = result.command[0] if result.command else ""
    state.auth.record_audit(
        workspace_id,
        _actor(session),
        "workspace.command",
        target=executable[:200],
        metadata={
            "passed": result.passed,
            "exit_code": result.exit_code,
            "timed_out": result.timed_out,
            "unavailable": result.unavailable,
            "duration_ms": result.duration_ms,
            "failed": result.failed,
        },
    )
    return result.as_dict() | {"root": str(workspace.root)}


@router.get("/v1/ops/workspace/git/status")
async def git_status(request: Request, root: str | None = None) -> dict[str, Any]:
    state = _state(request)
    workspace_id = _guard(state, request)
    git, _workspace_obj = _git(state, root, workspace_id)
    try:
        return git.status()
    except GitError as exc:
        raise OpenAIHTTPError(400, str(exc), code="git_error") from exc


@router.get("/v1/ops/workspace/git/diff")
async def git_diff(
    request: Request,
    root: str | None = None,
    path: str | None = None,
    staged: bool = False,
) -> dict[str, Any]:
    state = _state(request)
    workspace_id = _guard(state, request)
    git, _workspace_obj = _git(state, root, workspace_id)
    try:
        return git.diff(path, staged=staged)
    except GitError as exc:
        raise OpenAIHTTPError(400, str(exc), code="git_error") from exc


@router.get("/v1/ops/workspace/git/branches")
async def git_branches(
    request: Request,
    root: str | None = None,
    url: str | None = None,
) -> dict[str, Any]:
    state = _state(request)
    workspace_id = _guard(state, request)
    try:
        if url:
            return remote_branches(url)
        git, _workspace_obj = _git(state, root, workspace_id)
        return {"current": git.branch(), "branches": git.local_branches()}
    except GitError as exc:
        raise OpenAIHTTPError(400, str(exc), code="git_error") from exc


@router.post("/v1/ops/workspace/git/stage")
async def git_stage(request: Request, payload: StageRequest) -> dict[str, Any]:
    state = _state(request)
    session, workspace_id = _scope(state, request)
    git, _workspace_obj = _git(state, payload.root, workspace_id)
    try:
        result = git.stage(payload.paths)
    except GitError as exc:
        raise OpenAIHTTPError(400, str(exc), code="git_error") from exc
    state.auth.record_audit(
        workspace_id,
        _actor(session),
        "workspace.git.stage",
        target=str(git.root),
        metadata={"paths": payload.paths[:50], "count": len(payload.paths)},
    )
    return result


@router.post("/v1/ops/workspace/git/commit")
async def git_commit(request: Request, payload: CommitRequest) -> dict[str, Any]:
    state = _state(request)
    session, workspace_id = _scope(state, request)
    git, _workspace_obj = _git(state, payload.root, workspace_id)
    try:
        result = git.commit(payload.message)
    except GitError as exc:
        raise OpenAIHTTPError(400, str(exc), code="git_error") from exc
    state.auth.record_audit(
        workspace_id,
        _actor(session),
        "workspace.git.commit",
        target=str(git.root),
        metadata={"message_length": len(payload.message), "branch": result["status"]["branch"]},
    )
    return result


@router.post("/v1/ops/workspace/git/clone")
async def git_clone(request: Request, payload: CloneRequest) -> dict[str, Any]:
    state = _state(request)
    session, workspace_id = _scope(state, request)
    try:
        base = state.tasks.resolve_project_root(payload.root or ".", workspace_id=workspace_id)
    except ValueError as exc:
        raise OpenAIHTTPError(400, str(exc), code="invalid_project_root") from exc
    try:
        result = clone_repository(
            base,
            url=payload.url,
            target=payload.target,
            branch=payload.branch,
        )
    except GitError as exc:
        raise OpenAIHTTPError(400, str(exc), code="git_error") from exc
    try:
        profile = detect_project(Path(result["root"]))
        result["project"] = profile.as_dict()
    except (ValueError, OSError):
        result["project"] = None
    state.auth.record_audit(
        workspace_id,
        _actor(session),
        "workspace.git.import",
        target=result["root"],
        metadata={
            "host": _url_host(payload.url),
            "branch": result.get("branch", ""),
            "target": payload.target,
        },
    )
    return result


@router.post("/v1/ops/workspace/git/operation")
async def git_operation(request: Request, payload: GitOperationRequest) -> dict[str, Any]:
    state = _state(request)
    session, workspace_id = _scope(state, request)
    git, _workspace_obj = _git(state, payload.root, workspace_id)
    operation = payload.operation.strip().lower()
    try:
        remote = validate_remote(payload.remote)
        branch = validate_branch(payload.branch) if payload.branch else ""
        args, summary = git.operation_args(operation, remote=remote, branch=branch)
    except GitError as exc:
        raise OpenAIHTTPError(400, str(exc), code="git_error") from exc
    actor = _actor(session)
    approval_key = {
        "kind": "git_operation",
        "operation": operation,
        "args": args,
        "project_root": str(git.root),
    }
    if payload.approval_id is None:
        approval = state.approvals.create(
            session_id=f"workspace-git:{workspace_id}",
            run_id=f"git-{uuid.uuid4().hex[:12]}",
            step_index=-1,
            action=f"git.{operation}",
            risk="high",
            summary=summary,
            diff="",
            payload=approval_key,
            user_id=actor,
            workspace_id=workspace_id,
            requested_by=actor,
        )
        state.auth.record_audit(
            workspace_id,
            actor,
            "workspace.git.approval_requested",
            target=operation,
            metadata={"approval_id": approval.approval_id, "args": args},
        )
        return {
            "executed": False,
            "approval_required": True,
            "approval": approval.as_dict(),
            "summary": summary,
        }
    existing = state.approvals.get(payload.approval_id, workspace_id=workspace_id)
    if existing is None:
        raise OpenAIHTTPError(404, "approval not found", code="not_found")
    approval = existing
    recorded = approval.payload
    if (
        recorded.get("kind") != "git_operation"
        or recorded.get("operation") != operation
        or recorded.get("args") != args
        or recorded.get("project_root") != str(git.root)
    ):
        raise OpenAIHTTPError(
            409,
            "approval does not match this Git operation",
            code="approval_mismatch",
        )
    if approval.state != "approved":
        raise OpenAIHTTPError(
            409,
            f"approval is {approval.state}; only approved operations may run",
            code="approval_not_approved",
        )
    if not state.workspace_history.consume_approval(
        approval.approval_id,
        workspace_id=workspace_id,
        result={"args": args, "operation": operation},
    ):
        raise OpenAIHTTPError(
            409,
            "approval has already been used",
            code="approval_already_used",
        )
    try:
        result = git.run_operation(operation, remote=remote, branch=branch)
    except GitError as exc:
        state.auth.record_audit(
            workspace_id,
            actor,
            "workspace.git.operation_failed",
            target=operation,
            metadata={"approval_id": approval.approval_id, "error": str(exc)[:200]},
        )
        raise OpenAIHTTPError(400, str(exc), code="git_error") from exc
    state.auth.record_audit(
        workspace_id,
        actor,
        "workspace.git.operation",
        target=operation,
        metadata={
            "approval_id": approval.approval_id,
            "args": args,
            "output_chars": len(result.get("output", "")),
        },
    )
    return {
        "executed": True,
        "approval_required": False,
        "approval_id": approval.approval_id,
        "result": result,
    }
