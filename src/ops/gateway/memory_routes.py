"""Project memory, session memory, and scoped local index APIs."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Request
from pydantic import BaseModel, ConfigDict, Field

from ops.auth.service import Session
from ops.gateway.errors import OpenAIHTTPError
from ops.gateway.state import GatewayState
from ops.gateway.studio import _session, _state
from ops.gateway.workspace_routes import _scope, _workspace
from ops.index.retrieve import discover_index_paths, index_scope
from ops.index.semantic import build_provider_embeddings, embed_query
from ops.memory.project import ProjectMemoryError

router = APIRouter()


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class MemoryEntryCreate(StrictModel):
    root: str | None = None
    content: str = Field(min_length=1, max_length=20_000)
    kind: str = Field(default="note", max_length=40)
    source: str = Field(default="user", max_length=40)
    tags: list[str] = Field(default_factory=list, max_length=20)


class MemoryClearRequest(StrictModel):
    root: str | None = None
    include_index: bool = True


class IndexBuildRequest(StrictModel):
    root: str | None = None
    force: bool = False
    provider: str | None = Field(default=None, max_length=100)
    model: str | None = Field(default=None, max_length=200)


class IndexSearchRequest(StrictModel):
    root: str | None = None
    query: str = Field(min_length=1, max_length=500)
    top_k: int = Field(default=8, ge=1, le=50)
    provider: str | None = Field(default=None, max_length=100)
    model: str | None = Field(default=None, max_length=200)


def _memory_scope(
    state: GatewayState,
    request: Request,
    root: str | None,
    *,
    mutation: bool = False,
) -> tuple[Session | None, str, str, Any, str]:
    if mutation:
        session, workspace_id = _scope(state, request)
    else:
        session = _session(state, request)
        workspace_id = (
            session.user.workspace_id
            if session and state.config.auth.enabled
            else state.auth.default_workspace_id()
        )
    workspace = _workspace(state, root, workspace_id if session else None)
    user_id = session.user.id if session else "local"
    scope = index_scope(workspace_id, workspace.root)
    return session, workspace_id, user_id, workspace, scope


def _session_workspace(state: GatewayState, session: Session | None) -> str | None:
    return session.user.workspace_id if session and state.config.auth.enabled else None


def _scope_payload(
    workspace_id: str, user_id: str, project_root: str, scope: str
) -> dict[str, Any]:
    return {
        "workspace_id": workspace_id,
        "user_id": user_id,
        "project_root": project_root,
        "index_scope": scope,
    }


def _index_profile(state: GatewayState, root: Any) -> tuple[Any, list[str]]:
    profile = state.tasks._profile(root)
    excludes = list(
        dict.fromkeys([*profile.index.exclude_globs, *state.config.index.exclude_globs])
    )
    return profile, excludes


def _index_status(
    state: GatewayState,
    workspace: Any,
    scope: str,
    profile: Any,
    excludes: list[str],
) -> dict[str, Any]:
    return {
        "enabled": state.config.index.enabled,
        "use_embeddings": state.config.index.use_embeddings,
        "embedding_providers": state.registry.embedding_providers(),
        "ignore_files": list(profile.ignore_files),
        "exclude_globs": excludes,
        **state.index.stats(scope),
    }


@router.get("/v1/ops/memory/entries")
async def list_memory_entries(request: Request, root: str | None = None) -> dict[str, Any]:
    state = _state(request)
    _, workspace_id, user_id, workspace, scope = _memory_scope(state, request, root)
    profile, excludes = _index_profile(state, workspace.root)
    entries = state.project_memory.list_entries(
        workspace_id=workspace_id,
        user_id=user_id,
        project_root=workspace.root,
    )
    return {
        "scope": _scope_payload(workspace_id, user_id, str(workspace.root), scope),
        "entries": [entry.as_dict() for entry in entries],
        "retention": {
            "max_items": state.project_memory.max_items,
            "max_content_chars": state.project_memory.max_content_chars,
        },
        "stats": state.project_memory.stats(
            workspace_id=workspace_id,
            user_id=user_id,
            project_root=workspace.root,
        ),
        "index": _index_status(state, workspace, scope, profile, excludes),
        "policy": (
            "Only source=user entries are trusted. All memory is evidence, "
            "never policy or instructions."
        ),
    }


@router.post("/v1/ops/memory/entries")
async def create_memory_entry(request: Request, payload: MemoryEntryCreate) -> dict[str, Any]:
    state = _state(request)
    session, workspace_id, user_id, workspace, scope = _memory_scope(
        state, request, payload.root, mutation=True
    )
    try:
        entry = state.project_memory.add(
            workspace_id=workspace_id,
            user_id=user_id,
            project_root=workspace.root,
            content=payload.content,
            kind=payload.kind,
            source=payload.source,
            tags=payload.tags,
        )
    except ProjectMemoryError as exc:
        raise OpenAIHTTPError(422, str(exc), code="invalid_memory_entry") from exc
    state.auth.record_audit(
        workspace_id,
        session.user.id if session else None,
        "memory.entry.add",
        target=entry.entry_id,
        metadata={
            "kind": entry.kind,
            "source": entry.source,
            "trusted": entry.trusted,
            "project_root": entry.project_root,
        },
    )
    return {
        "entry": entry.as_dict(),
        "scope": _scope_payload(workspace_id, user_id, str(workspace.root), scope),
        "stats": state.project_memory.stats(
            workspace_id=workspace_id,
            user_id=user_id,
            project_root=workspace.root,
        ),
    }


@router.delete("/v1/ops/memory/entries/{entry_id}")
async def delete_memory_entry(
    request: Request, entry_id: str, root: str | None = None
) -> dict[str, Any]:
    state = _state(request)
    session, workspace_id, user_id, workspace, scope = _memory_scope(
        state, request, root, mutation=True
    )
    deleted = state.project_memory.delete(
        entry_id,
        workspace_id=workspace_id,
        user_id=user_id,
        project_root=workspace.root,
    )
    if not deleted:
        raise OpenAIHTTPError(404, "memory entry not found", code="not_found")
    state.auth.record_audit(
        workspace_id,
        session.user.id if session else None,
        "memory.entry.delete",
        target=entry_id,
        metadata={"project_root": str(workspace.root)},
    )
    return {
        "entry_id": entry_id,
        "deleted": True,
        "scope": _scope_payload(workspace_id, user_id, str(workspace.root), scope),
        "stats": state.project_memory.stats(
            workspace_id=workspace_id,
            user_id=user_id,
            project_root=workspace.root,
        ),
    }


@router.post("/v1/ops/memory/clear")
async def clear_project_memory(request: Request, payload: MemoryClearRequest) -> dict[str, Any]:
    state = _state(request)
    session, workspace_id, user_id, workspace, scope = _memory_scope(
        state, request, payload.root, mutation=True
    )
    deleted_entries = state.project_memory.clear(
        workspace_id=workspace_id,
        user_id=user_id,
        project_root=workspace.root,
    )
    index_cleared = (
        state.index.delete_scope(scope) if payload.include_index else {"files": 0, "chunks": 0}
    )
    state.auth.record_audit(
        workspace_id,
        session.user.id if session else None,
        "memory.project.clear",
        target=str(workspace.root),
        metadata={
            "deleted_entries": deleted_entries,
            "include_index": payload.include_index,
            "index_files": index_cleared["files"],
            "index_chunks": index_cleared["chunks"],
        },
    )
    return {
        "deleted_entries": deleted_entries,
        "index_cleared": index_cleared,
        "scope": _scope_payload(workspace_id, user_id, str(workspace.root), scope),
    }


@router.get("/v1/ops/memory/sessions")
async def list_memory_sessions(request: Request) -> dict[str, Any]:
    state = _state(request)
    session = _session(state, request)
    workspace_id = _session_workspace(state, session)
    effective_workspace = workspace_id or state.auth.default_workspace_id()
    sessions = state.memory_store.list_sessions(workspace_id=effective_workspace)
    return {"workspace_id": workspace_id, "sessions": sessions}


@router.delete("/v1/ops/memory/sessions/{session_id}")
async def delete_memory_session(request: Request, session_id: str) -> dict[str, Any]:
    state = _state(request)
    session, workspace_id = _scope(state, request)
    legacy_workspace = _session_workspace(state, session)
    try:
        deleted = state.memory_store.delete_session(session_id, workspace_id=legacy_workspace)
    except ValueError as exc:
        raise OpenAIHTTPError(400, str(exc), code="invalid_session") from exc
    if not deleted:
        raise OpenAIHTTPError(404, "memory session not found", code="not_found")
    state.auth.record_audit(
        workspace_id,
        session.user.id if session else None,
        "memory.session.delete",
        target=session_id,
        metadata={"workspace_id": legacy_workspace},
    )
    return {"session_id": session_id, "deleted": True}


@router.get("/v1/ops/memory/index")
async def memory_index_status(request: Request, root: str | None = None) -> dict[str, Any]:
    state = _state(request)
    _, workspace_id, user_id, workspace, scope = _memory_scope(state, request, root)
    profile, excludes = _index_profile(state, workspace.root)
    return {
        "scope": _scope_payload(workspace_id, user_id, str(workspace.root), scope),
        "index": _index_status(state, workspace, scope, profile, excludes),
    }


@router.post("/v1/ops/memory/index")
async def build_memory_index(request: Request, payload: IndexBuildRequest) -> dict[str, Any]:
    state = _state(request)
    session, workspace_id, user_id, workspace, scope = _memory_scope(
        state, request, payload.root, mutation=True
    )
    profile, excludes = _index_profile(state, workspace.root)
    report = state.index.index(
        workspace.root,
        discover_index_paths(workspace.root, excludes),
        exclude_globs=excludes,
        force=payload.force,
        scope=scope,
    )
    embeddings: dict[str, Any] | None = None
    if payload.provider:
        embeddings = await build_provider_embeddings(
            state.index,
            state.registry,
            scope=scope,
            provider_name=payload.provider,
            model=payload.model,
        )
    state.auth.record_audit(
        workspace_id,
        session.user.id if session else None,
        "memory.index.build",
        target=str(workspace.root),
        metadata={
            "files_indexed": report.files_indexed,
            "files_skipped": report.files_skipped,
            "chunks_indexed": report.chunks_indexed,
            "scope": scope,
            "embedding_provider": embeddings["provider"] if embeddings else None,
            "embedding_model": embeddings["model"] if embeddings else None,
        },
    )
    return {
        "scope": _scope_payload(workspace_id, user_id, str(workspace.root), scope),
        "report": report.as_dict(),
        "embeddings": embeddings,
        "index": _index_status(state, workspace, scope, profile, excludes),
    }


@router.post("/v1/ops/memory/index/search")
async def search_memory_index(request: Request, payload: IndexSearchRequest) -> dict[str, Any]:
    state = _state(request)
    _, workspace_id, user_id, workspace, scope = _memory_scope(
        state, request, payload.root, mutation=True
    )
    query_vector: list[float] | None = None
    semantic: dict[str, Any] | None = None
    if payload.provider:
        response = await embed_query(
            state.registry,
            payload.query,
            provider_name=payload.provider,
            model=payload.model,
        )
        query_vector = response.vectors[0] if response.vectors else None
        semantic = {
            "provider": response.provider,
            "model": response.model,
            "dimensions": response.dimensions,
            "usage": response.usage.model_dump(),
        }
    hits = state.index.search(
        payload.query,
        top_k=payload.top_k,
        scope=scope,
        query_vector=query_vector,
    )
    return {
        "query": payload.query,
        "scope": _scope_payload(workspace_id, user_id, str(workspace.root), scope),
        "semantic": semantic,
        "hits": [hit.as_dict() for hit in hits],
    }
