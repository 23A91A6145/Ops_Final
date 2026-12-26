"""Persistent SDLC workflow board, citations, approval gates, and release prep APIs."""

from __future__ import annotations

from typing import Any, NoReturn

from fastapi import APIRouter, Request
from pydantic import BaseModel, ConfigDict, Field

from ops.auth.service import Session
from ops.gateway.errors import OpenAIHTTPError
from ops.gateway.state import GatewayState
from ops.gateway.studio import _session, _state
from ops.gateway.workspace_routes import _scope, _workspace
from ops.workflows.release import config_checks, release_readiness
from ops.workflows.store import WorkflowConflict, WorkflowError, WorkflowNotFound

router = APIRouter()


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class WorkflowCreate(StrictModel):
    title: str = Field(min_length=1, max_length=160)
    goal: str = Field(min_length=1, max_length=4000)
    root: str | None = None


class WorkflowStatusUpdate(StrictModel):
    status: str = Field(min_length=1, max_length=40)


class WorkflowTaskCreate(StrictModel):
    title: str = Field(min_length=1, max_length=200)
    stage: str = Field(default="planning", max_length=40)
    status: str = Field(default="todo", max_length=40)
    priority: str = Field(default="medium", max_length=20)
    risk: str = Field(default="medium", max_length=20)
    estimate_minutes: int | None = Field(default=None, ge=1, le=100_000)


class WorkflowTaskUpdate(StrictModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    stage: str | None = Field(default=None, max_length=40)
    status: str | None = Field(default=None, max_length=40)
    priority: str | None = Field(default=None, max_length=20)
    risk: str | None = Field(default=None, max_length=20)
    estimate_minutes: int | None = Field(default=None, ge=1, le=100_000)
    clear_estimate: bool = False


class WorkflowCitationCreate(StrictModel):
    claim: str = Field(min_length=1, max_length=2000)
    label: str = Field(min_length=1, max_length=40)
    source_url: str | None = Field(default=None, max_length=2048)
    excerpt: str | None = Field(default=None, max_length=4000)


class WorkflowGateCreate(StrictModel):
    name: str = Field(min_length=1, max_length=120)
    risk: str = Field(default="medium", max_length=20)
    summary: str = Field(min_length=1, max_length=4000)


class WorkflowGateDecision(StrictModel):
    decision: str = Field(min_length=1, max_length=20)
    note: str = Field(default="", max_length=2000)


def _read_scope(state: GatewayState, request: Request) -> tuple[Session | None, str]:
    session = _session(state, request)
    workspace_id = session.user.workspace_id if session else state.auth.default_workspace_id()
    return session, workspace_id


def _actor(session: Session | None) -> str:
    return session.user.id if session else "local"


def _raise(exc: WorkflowError) -> NoReturn:
    if isinstance(exc, WorkflowNotFound):
        raise OpenAIHTTPError(404, str(exc), code="not_found") from exc
    if isinstance(exc, WorkflowConflict):
        raise OpenAIHTTPError(409, str(exc), code="workflow_conflict") from exc
    raise OpenAIHTTPError(422, str(exc), code="invalid_workflow") from exc


@router.get("/v1/ops/workflows")
async def list_workflows(
    request: Request,
    status: str | None = None,
    limit: int = 50,
) -> dict[str, Any]:
    state = _state(request)
    _, workspace_id = _read_scope(state, request)
    try:
        workflows = state.workflows.list_workflows(
            workspace_id=workspace_id,
            status=status or None,
            limit=max(1, min(200, limit)),
        )
    except WorkflowError as exc:
        _raise(exc)
    rows = [workflow.as_dict() for workflow in workflows]
    return {"workspace_id": workspace_id, "count": len(rows), "workflows": rows}


@router.post("/v1/ops/workflows")
async def create_workflow(request: Request, payload: WorkflowCreate) -> dict[str, Any]:
    state = _state(request)
    session, workspace_id = _scope(state, request)
    workspace = _workspace(state, payload.root, workspace_id)
    try:
        workflow = state.workflows.create(
            workspace_id=workspace_id,
            title=payload.title,
            goal=payload.goal,
            project_root=str(workspace.root),
            created_by=_actor(session),
        )
        snapshot = state.workflows.snapshot(workflow.workflow_id, workspace_id=workspace_id)
    except WorkflowError as exc:
        _raise(exc)
    state.auth.record_audit(
        workspace_id,
        _actor(session),
        "workflow.create",
        target=workflow.workflow_id,
        metadata={"project_root": workflow.project_root},
    )
    return snapshot


@router.get("/v1/ops/workflows/{workflow_id}")
async def get_workflow(request: Request, workflow_id: str) -> dict[str, Any]:
    state = _state(request)
    _, workspace_id = _read_scope(state, request)
    try:
        return state.workflows.snapshot(workflow_id, workspace_id=workspace_id)
    except WorkflowError as exc:
        _raise(exc)


@router.post("/v1/ops/workflows/{workflow_id}/status")
async def set_workflow_status(
    request: Request, workflow_id: str, payload: WorkflowStatusUpdate
) -> dict[str, Any]:
    state = _state(request)
    session, workspace_id = _scope(state, request)
    try:
        workflow = state.workflows.set_status(
            workflow_id, workspace_id=workspace_id, status=payload.status
        )
        snapshot = state.workflows.snapshot(workflow_id, workspace_id=workspace_id)
    except WorkflowError as exc:
        _raise(exc)
    state.auth.record_audit(
        workspace_id,
        _actor(session),
        "workflow.status",
        target=workflow_id,
        metadata={"status": workflow.status},
    )
    return snapshot


@router.delete("/v1/ops/workflows/{workflow_id}")
async def delete_workflow(request: Request, workflow_id: str) -> dict[str, Any]:
    state = _state(request)
    session, workspace_id = _scope(state, request)
    try:
        state.workflows.delete_workflow(workflow_id, workspace_id=workspace_id)
    except WorkflowError as exc:
        _raise(exc)
    state.auth.record_audit(
        workspace_id,
        _actor(session),
        "workflow.delete",
        target=workflow_id,
        metadata={},
    )
    return {"workflow_id": workflow_id, "deleted": True}


@router.post("/v1/ops/workflows/{workflow_id}/tasks")
async def add_workflow_task(
    request: Request, workflow_id: str, payload: WorkflowTaskCreate
) -> dict[str, Any]:
    state = _state(request)
    session, workspace_id = _scope(state, request)
    try:
        task = state.workflows.add_task(
            workflow_id=workflow_id,
            workspace_id=workspace_id,
            title=payload.title,
            stage=payload.stage,
            status=payload.status,
            priority=payload.priority,
            risk=payload.risk,
            estimate_minutes=payload.estimate_minutes,
        )
        snapshot = state.workflows.snapshot(workflow_id, workspace_id=workspace_id)
    except WorkflowError as exc:
        _raise(exc)
    state.auth.record_audit(
        workspace_id,
        _actor(session),
        "workflow.task.add",
        target=task.task_id,
        metadata={
            "workflow_id": workflow_id,
            "stage": task.stage,
            "status": task.status,
            "priority": task.priority,
            "risk": task.risk,
        },
    )
    return {"task": task.as_dict(), "snapshot": snapshot}


@router.patch("/v1/ops/workflows/{workflow_id}/tasks/{task_id}")
async def update_workflow_task(
    request: Request, workflow_id: str, task_id: str, payload: WorkflowTaskUpdate
) -> dict[str, Any]:
    state = _state(request)
    session, workspace_id = _scope(state, request)
    try:
        task = state.workflows.update_task(
            task_id,
            workflow_id=workflow_id,
            workspace_id=workspace_id,
            title=payload.title,
            stage=payload.stage,
            status=payload.status,
            priority=payload.priority,
            risk=payload.risk,
            estimate_minutes=payload.estimate_minutes,
            clear_estimate=payload.clear_estimate,
        )
        snapshot = state.workflows.snapshot(workflow_id, workspace_id=workspace_id)
    except WorkflowError as exc:
        _raise(exc)
    state.auth.record_audit(
        workspace_id,
        _actor(session),
        "workflow.task.update",
        target=task_id,
        metadata={
            "workflow_id": workflow_id,
            "stage": task.stage,
            "status": task.status,
            "priority": task.priority,
            "risk": task.risk,
        },
    )
    return {"task": task.as_dict(), "snapshot": snapshot}


@router.post("/v1/ops/workflows/{workflow_id}/citations")
async def add_workflow_citation(
    request: Request, workflow_id: str, payload: WorkflowCitationCreate
) -> dict[str, Any]:
    state = _state(request)
    session, workspace_id = _scope(state, request)
    try:
        citation = state.workflows.add_citation(
            workflow_id=workflow_id,
            workspace_id=workspace_id,
            claim=payload.claim,
            label=payload.label,
            source_url=payload.source_url,
            excerpt=payload.excerpt,
            created_by=_actor(session),
        )
        snapshot = state.workflows.snapshot(workflow_id, workspace_id=workspace_id)
    except WorkflowError as exc:
        _raise(exc)
    state.auth.record_audit(
        workspace_id,
        _actor(session),
        "workflow.citation.add",
        target=citation.citation_id,
        metadata={"workflow_id": workflow_id, "label": citation.label},
    )
    return {"citation": citation.as_dict(), "snapshot": snapshot}


@router.post("/v1/ops/workflows/{workflow_id}/gates")
async def add_workflow_gate(
    request: Request, workflow_id: str, payload: WorkflowGateCreate
) -> dict[str, Any]:
    state = _state(request)
    session, workspace_id = _scope(state, request)
    try:
        gate = state.workflows.add_gate(
            workflow_id=workflow_id,
            workspace_id=workspace_id,
            name=payload.name,
            risk=payload.risk,
            summary=payload.summary,
            requested_by=_actor(session),
        )
        snapshot = state.workflows.snapshot(workflow_id, workspace_id=workspace_id)
    except WorkflowError as exc:
        _raise(exc)
    state.auth.record_audit(
        workspace_id,
        _actor(session),
        "workflow.gate.add",
        target=gate.gate_id,
        metadata={"workflow_id": workflow_id, "name": gate.name, "risk": gate.risk},
    )
    return {"gate": gate.as_dict(), "snapshot": snapshot}


@router.post("/v1/ops/workflows/{workflow_id}/gates/{gate_id}/decision")
async def decide_workflow_gate(
    request: Request,
    workflow_id: str,
    gate_id: str,
    payload: WorkflowGateDecision,
) -> dict[str, Any]:
    state = _state(request)
    session, workspace_id = _scope(state, request)
    try:
        gate = state.workflows.decide_gate(
            gate_id,
            workflow_id=workflow_id,
            workspace_id=workspace_id,
            decision=payload.decision.strip().lower(),
            actor=_actor(session),
            note=payload.note,
        )
        snapshot = state.workflows.snapshot(workflow_id, workspace_id=workspace_id)
    except WorkflowError as exc:
        _raise(exc)
    state.auth.record_audit(
        workspace_id,
        _actor(session),
        "workflow.gate.decide",
        target=gate_id,
        metadata={
            "workflow_id": workflow_id,
            "name": gate.name,
            "state": gate.state,
            "risk": gate.risk,
        },
    )
    return {"gate": gate.as_dict(), "snapshot": snapshot}


@router.get("/v1/ops/workflows/{workflow_id}/release-readiness")
async def workflow_release_readiness(request: Request, workflow_id: str) -> dict[str, Any]:
    state = _state(request)
    _, workspace_id = _read_scope(state, request)
    try:
        snapshot = state.workflows.snapshot(workflow_id, workspace_id=workspace_id)
    except WorkflowError as exc:
        _raise(exc)
    return release_readiness(snapshot, config_checks_result=config_checks(state.config))
