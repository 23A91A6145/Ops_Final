from __future__ import annotations

from pathlib import Path

import pytest
from fastapi import FastAPI
from httpx import AsyncClient

from ops.config import AppConfig
from ops.gateway.state import GatewayState
from ops.workflows.release import config_checks, release_readiness
from ops.workflows.store import (
    WorkflowConflict,
    WorkflowError,
    WorkflowNotFound,
    WorkflowStore,
)

PASSWORD = "correct horse battery staple"
EMAIL = "admin@example.com"


def _store(tmp_path: Path, **kwargs: object) -> WorkflowStore:
    return WorkflowStore(tmp_path / "workflows.db", **kwargs)


def _ready_snapshot(store: WorkflowStore, root: Path) -> tuple[str, str, str]:
    workflow = store.create(
        workspace_id="ws-1",
        title="Ship release",
        goal="Plan a safe release",
        project_root=root,
        created_by="alice",
    )
    task = store.add_task(
        workflow_id=workflow.workflow_id,
        workspace_id="ws-1",
        title="Run tests",
        stage="verification",
        status="done",
    )
    store.add_citation(
        workflow_id=workflow.workflow_id,
        workspace_id="ws-1",
        claim="Tests pass locally",
        label="fact",
        source_url="https://docs.pytest.org/en/stable/",
        excerpt="pytest documentation",
        created_by="alice",
    )
    gate = store.add_gate(
        workflow_id=workflow.workflow_id,
        workspace_id="ws-1",
        name="release",
        risk="high",
        summary="Approve release plan",
        requested_by="alice",
    )
    store.decide_gate(
        gate.gate_id,
        workflow_id=workflow.workflow_id,
        workspace_id="ws-1",
        decision="approve",
        actor="alice",
        note="looks good",
    )
    return workflow.workflow_id, task.task_id, gate.gate_id


def test_workflow_store_is_isolated_redacts_and_enforces_limits(tmp_path: Path) -> None:
    root = tmp_path / "project"
    root.mkdir()
    store = _store(tmp_path, max_tasks=2, max_citations=1, max_gates=1)
    workflow = store.create(
        workspace_id="ws-1",
        title="Release api_key=supersecret123",
        goal="Ship token=supersecret123 safely",
        project_root=root,
        created_by="alice",
    )
    assert workflow.workflow_id.startswith("wf-")
    assert workflow.status == "planned"
    assert "supersecret123" not in workflow.title
    assert "supersecret123" not in workflow.goal

    other = store.create(
        workspace_id="ws-2",
        title="Other workspace",
        goal="Hidden",
        project_root=root,
        created_by="bob",
    )
    assert store.list_workflows(workspace_id="ws-1") == [workflow]
    assert [item.workflow_id for item in store.list_workflows(workspace_id="ws-1")] == [
        workflow.workflow_id
    ]
    with pytest.raises(WorkflowNotFound):
        store.get(other.workflow_id, workspace_id="ws-1")
    with pytest.raises(WorkflowNotFound):
        store.snapshot(workflow.workflow_id, workspace_id="ws-2")
    assert store.delete_workflow(other.workflow_id, workspace_id="ws-2") is True
    with pytest.raises(WorkflowNotFound):
        store.get(other.workflow_id, workspace_id="ws-2")

    with pytest.raises(WorkflowError):
        store.create(
            workspace_id="",
            title="Missing scope",
            goal="No workspace",
            project_root=root,
            created_by="alice",
        )
    first = store.add_task(
        workflow_id=workflow.workflow_id,
        workspace_id="ws-1",
        title="Research",
        stage="research",
        estimate_minutes=30,
    )
    second = store.add_task(
        workflow_id=workflow.workflow_id,
        workspace_id="ws-1",
        title="Plan",
        stage="planning",
        status="in_progress",
        priority="high",
        risk="low",
    )
    with pytest.raises(WorkflowError):
        store.add_task(
            workflow_id=workflow.workflow_id,
            workspace_id="ws-1",
            title="Overflow",
        )
    with pytest.raises(WorkflowError):
        store.add_task(
            workflow_id=workflow.workflow_id,
            workspace_id="ws-2",
            title="Cross workspace task",
        )
    updated = store.update_task(
        first.task_id,
        workflow_id=workflow.workflow_id,
        workspace_id="ws-1",
        status="done",
        estimate_minutes=45,
    )
    assert updated.status == "done"
    assert updated.estimate_minutes == 45
    cleared = store.update_task(
        second.task_id,
        workflow_id=workflow.workflow_id,
        workspace_id="ws-1",
        clear_estimate=True,
        status="blocked",
    )
    assert cleared.estimate_minutes is None
    assert cleared.status == "blocked"
    with pytest.raises(WorkflowError):
        store.update_task(
            first.task_id,
            workflow_id=workflow.workflow_id,
            workspace_id="ws-1",
            stage="unknown",
        )
    with pytest.raises(WorkflowError):
        store.update_task(
            first.task_id,
            workflow_id=workflow.workflow_id,
            workspace_id="ws-1",
            estimate_minutes=0,
        )
    with pytest.raises(WorkflowNotFound):
        store.update_task(
            first.task_id,
            workflow_id=workflow.workflow_id,
            workspace_id="ws-2",
            title="Other workspace",
        )

    with pytest.raises(WorkflowError):
        store.add_citation(
            workflow_id=workflow.workflow_id,
            workspace_id="ws-1",
            claim="Missing evidence",
            label="fact",
            source_url=None,
            excerpt=None,
            created_by="alice",
        )
    with pytest.raises(WorkflowError):
        store.add_citation(
            workflow_id=workflow.workflow_id,
            workspace_id="ws-1",
            claim="Credentials in URL",
            label="fact",
            source_url="https://user:pass@example.com/source",
            excerpt="source",
            created_by="alice",
        )
    with pytest.raises(WorkflowError):
        store.add_citation(
            workflow_id=workflow.workflow_id,
            workspace_id="ws-1",
            claim="Bad label",
            label="opinion",
            source_url="https://example.com",
            excerpt="source",
            created_by="alice",
        )
    citation = store.add_citation(
        workflow_id=workflow.workflow_id,
        workspace_id="ws-1",
        claim="Likely fast api_key=supersecret123",
        label="fact",
        source_url="https://docs.pytest.org/en/stable/",
        excerpt="excerpt token=supersecret123",
        created_by="alice",
    )
    assert citation.label == "fact"
    assert "supersecret123" not in citation.claim
    assert "supersecret123" not in (citation.excerpt or "")
    with pytest.raises(WorkflowError):
        store.add_citation(
            workflow_id=workflow.workflow_id,
            workspace_id="ws-1",
            claim="Assumption over cap",
            label="assumption",
            source_url=None,
            excerpt=None,
            created_by="alice",
        )

    with pytest.raises(WorkflowError):
        store.add_gate(
            workflow_id=workflow.workflow_id,
            workspace_id="ws-1",
            name="unknown",
            risk="low",
            summary="Bad gate",
            requested_by="alice",
        )
    gate = store.add_gate(
        workflow_id=workflow.workflow_id,
        workspace_id="ws-1",
        name="release",
        risk="high",
        summary="Ship token=supersecret123",
        requested_by="alice",
    )
    assert gate.state == "pending"
    assert "supersecret123" not in gate.summary
    with pytest.raises(WorkflowError):
        store.add_gate(
            workflow_id=workflow.workflow_id,
            workspace_id="ws-1",
            name="merge",
            risk="low",
            summary="Over cap",
            requested_by="alice",
        )
    decided = store.decide_gate(
        gate.gate_id,
        workflow_id=workflow.workflow_id,
        workspace_id="ws-1",
        decision="approve",
        actor="alice",
        note="ok api_key=supersecret123",
    )
    assert decided.state == "approved"
    assert decided.decided_by == "alice"
    assert decided.decided_at is not None
    assert "supersecret123" not in decided.note
    with pytest.raises(WorkflowConflict):
        store.decide_gate(
            gate.gate_id,
            workflow_id=workflow.workflow_id,
            workspace_id="ws-1",
            decision="reject",
            actor="alice",
        )
    with pytest.raises(WorkflowError):
        store.decide_gate(
            gate.gate_id,
            workflow_id=workflow.workflow_id,
            workspace_id="ws-1",
            decision="maybe",
            actor="alice",
        )
    assert (
        store.set_status(workflow.workflow_id, workspace_id="ws-1", status="active").status
        == "active"
    )
    snapshot = store.snapshot(workflow.workflow_id, workspace_id="ws-1")
    assert snapshot["workflow"]["status"] == "active"
    assert len(snapshot["tasks"]) == 2
    assert len(snapshot["citations"]) == 1
    assert len(snapshot["gates"]) == 1
    assert store.delete_workflow(workflow.workflow_id, workspace_id="ws-1") is True
    with pytest.raises(WorkflowNotFound):
        store.list_tasks(workflow.workflow_id, workspace_id="ws-1")

    # Restart/persistence proof through file-backed store.
    reopened = WorkflowStore(store.path)
    wf2 = reopened.create(
        workspace_id="ws-1",
        title="Persisted",
        goal="survive reopen",
        project_root=root,
        created_by="alice",
    )
    reopened.add_task(workflow_id=wf2.workflow_id, workspace_id="ws-1", title="keep me")
    reopened2 = WorkflowStore(store.path)
    snap = reopened2.snapshot(wf2.workflow_id, workspace_id="ws-1")
    assert snap["workflow"]["title"] == "Persisted"
    assert [item["title"] for item in snap["tasks"]] == ["keep me"]


def test_release_readiness_blockers_ready_path_and_config_failures(
    tmp_path: Path, config: AppConfig
) -> None:
    root = tmp_path / "project"
    root.mkdir()
    store = _store(tmp_path)
    workflow = store.create(
        workspace_id="ws-1",
        title="Empty",
        goal="Show blockers",
        project_root=root,
        created_by="alice",
    )
    checks = config_checks(config)
    assert all(item["passed"] for item in checks)
    empty = release_readiness(
        store.snapshot(workflow.workflow_id, workspace_id="ws-1"),
        config_checks_result=checks,
    )
    assert empty["ready_for_release_planning"] is False
    assert empty["deployment_executed"] is False
    assert empty["mode"] == "planning_config_check_only"
    assert "workflow has no tasks" in empty["blockers"]
    assert "no fact-labelled citation with source URL and excerpt" in empty["blockers"]
    assert "no release approval gate recorded" in empty["blockers"]

    ready_id, task_id, gate_id = _ready_snapshot(store, root)
    snapshot = store.snapshot(ready_id, workspace_id="ws-1")
    # _ready_snapshot already approved the gate; pending/blocked state changes still matter.
    ready = release_readiness(snapshot, config_checks_result=checks)
    assert ready["ready_for_release_planning"] is True
    assert ready["blockers"] == []
    assert ready["tasks"] == {"total": 1, "done": 1, "unfinished": 0, "blocked": 0}
    assert ready["citations"] == {"facts": 1, "assumptions": 0, "total": 1}
    assert ready["gates"]["approved"] == 1
    assert ready["deployment_executed"] is False
    assert "No deployment" in ready["note"]

    store.update_task(
        task_id,
        workflow_id=ready_id,
        workspace_id="ws-1",
        status="blocked",
    )
    blocked = release_readiness(
        store.snapshot(ready_id, workspace_id="ws-1"),
        config_checks_result=checks,
    )
    assert blocked["ready_for_release_planning"] is False
    assert "1 task(s) are not done" in blocked["blockers"]
    assert "1 task(s) are blocked" in blocked["blockers"]

    rejected_store = _store(tmp_path / "rejected")
    rejected = rejected_store.create(
        workspace_id="ws-1",
        title="Rejected",
        goal="Block on rejection",
        project_root=root,
        created_by="alice",
    )
    rejected_store.add_citation(
        workflow_id=rejected.workflow_id,
        workspace_id="ws-1",
        claim="Assumption only",
        label="assumption",
        source_url=None,
        excerpt=None,
        created_by="alice",
    )
    gate = rejected_store.add_gate(
        workflow_id=rejected.workflow_id,
        workspace_id="ws-1",
        name="release",
        risk="high",
        summary="Reject this release plan",
        requested_by="alice",
    )
    rejected_store.decide_gate(
        gate.gate_id,
        workflow_id=rejected.workflow_id,
        workspace_id="ws-1",
        decision="reject",
        actor="alice",
    )
    rejected_report = release_readiness(
        rejected_store.snapshot(rejected.workflow_id, workspace_id="ws-1"),
        config_checks_result=checks,
    )
    assert rejected_report["ready_for_release_planning"] is False
    assert "1 approval gate(s) are rejected" in rejected_report["blockers"]
    assert "release gate is not approved" in rejected_report["blockers"]

    insecure = config.model_copy(deep=True)
    insecure.server.host = "0.0.0.0"
    insecure.server.password = None
    insecure_checks = config_checks(insecure)
    failed = release_readiness(
        store.snapshot(ready_id, workspace_id="ws-1"),
        config_checks_result=insecure_checks,
    )
    assert failed["ready_for_release_planning"] is False
    assert "config check failed: bind_security" in failed["blockers"]
    assert failed["deployment_executed"] is False


async def _signup(client: AsyncClient) -> tuple[str, str]:
    response = await client.post("/v1/ops/auth/signup", json={"email": EMAIL, "password": PASSWORD})
    assert response.status_code == 200, response.text
    body = response.json()
    return str(body["csrf"]), str(body["user"]["id"])


async def test_workflow_api_e2e_approval_gates_and_workspace_isolation(
    client: AsyncClient, app: FastAPI, config: AppConfig
) -> None:
    csrf, owner_id = await _signup(client)
    headers = {"x-ops-csrf": csrf}
    state: GatewayState = app.state.gateway

    created = await client.post(
        "/v1/ops/workflows",
        headers=headers,
        json={"title": "Ship P12", "goal": "Research, plan, verify, review", "root": "."},
    )
    assert created.status_code == 200, created.text
    snapshot = created.json()
    workflow_id = snapshot["workflow"]["workflow_id"]
    assert snapshot["workflow"]["created_by"] == owner_id
    assert snapshot["workflow"]["status"] == "planned"
    assert snapshot["tasks"] == []

    no_csrf = await client.post(
        "/v1/ops/workflows",
        json={"title": "Blocked", "goal": "No CSRF"},
    )
    assert no_csrf.status_code == 403

    listed = await client.get("/v1/ops/workflows")
    assert listed.status_code == 200
    assert [item["workflow_id"] for item in listed.json()["workflows"]] == [workflow_id]
    assert listed.json()["count"] == 1

    task_response = await client.post(
        f"/v1/ops/workflows/{workflow_id}/tasks",
        headers=headers,
        json={
            "title": "Verify tests",
            "stage": "verification",
            "status": "todo",
            "priority": "high",
            "risk": "medium",
            "estimate_minutes": 30,
        },
    )
    assert task_response.status_code == 200, task_response.text
    task_id = task_response.json()["task"]["task_id"]
    assert task_response.json()["snapshot"]["tasks"][0]["stage"] == "verification"

    bad_fact = await client.post(
        f"/v1/ops/workflows/{workflow_id}/citations",
        headers=headers,
        json={"claim": "Tests pass", "label": "fact"},
    )
    assert bad_fact.status_code == 422, bad_fact.text
    fact_response = await client.post(
        f"/v1/ops/workflows/{workflow_id}/citations",
        headers=headers,
        json={
            "claim": "Tests pass locally",
            "label": "fact",
            "source_url": "https://docs.pytest.org/en/stable/",
            "excerpt": "pytest documentation",
        },
    )
    assert fact_response.status_code == 200, fact_response.text
    assert fact_response.json()["citation"]["label"] == "fact"
    assumption_response = await client.post(
        f"/v1/ops/workflows/{workflow_id}/citations",
        headers=headers,
        json={"claim": "Release will be quick", "label": "assumption"},
    )
    assert assumption_response.status_code == 200, assumption_response.text
    assert assumption_response.json()["citation"]["label"] == "assumption"

    gate_response = await client.post(
        f"/v1/ops/workflows/{workflow_id}/gates",
        headers=headers,
        json={
            "name": "release",
            "risk": "high",
            "summary": "Approve release plan only; never deploy",
        },
    )
    assert gate_response.status_code == 200, gate_response.text
    gate_id = gate_response.json()["gate"]["gate_id"]
    assert gate_response.json()["gate"]["state"] == "pending"

    readiness = await client.get(f"/v1/ops/workflows/{workflow_id}/release-readiness")
    assert readiness.status_code == 200, readiness.text
    blocked = readiness.json()
    assert blocked["ready_for_release_planning"] is False
    assert blocked["deployment_executed"] is False
    assert blocked["mode"] == "planning_config_check_only"
    assert "1 task(s) are not done" in blocked["blockers"]
    assert "1 approval gate(s) are pending" in blocked["blockers"]

    decided = await client.post(
        f"/v1/ops/workflows/{workflow_id}/gates/{gate_id}/decision",
        headers=headers,
        json={"decision": "approve", "note": "plan looks safe"},
    )
    assert decided.status_code == 200, decided.text
    assert decided.json()["gate"]["state"] == "approved"
    conflict = await client.post(
        f"/v1/ops/workflows/{workflow_id}/gates/{gate_id}/decision",
        headers=headers,
        json={"decision": "reject"},
    )
    assert conflict.status_code == 409

    updated = await client.patch(
        f"/v1/ops/workflows/{workflow_id}/tasks/{task_id}",
        headers=headers,
        json={"status": "done"},
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["task"]["status"] == "done"

    final = await client.get(f"/v1/ops/workflows/{workflow_id}/release-readiness")
    assert final.status_code == 200, final.text
    report = final.json()
    assert report["ready_for_release_planning"] is True
    assert report["deployment_executed"] is False
    assert report["mode"] == "planning_config_check_only"
    assert report["blockers"] == []
    assert report["citations"] == {"facts": 1, "assumptions": 1, "total": 2}

    status_response = await client.post(
        f"/v1/ops/workflows/{workflow_id}/status",
        headers=headers,
        json={"status": "release_ready"},
    )
    assert status_response.status_code == 200, status_response.text
    assert status_response.json()["workflow"]["status"] == "release_ready"

    audit_actions = {
        event["action"]
        for event in state.auth.audit_events(workspace_id=state.auth.default_workspace_id())
    }
    assert {
        "workflow.create",
        "workflow.task.add",
        "workflow.task.update",
        "workflow.citation.add",
        "workflow.gate.add",
        "workflow.gate.decide",
        "workflow.status",
    }.issubset(audit_actions)

    other_workspace = state.auth.create_workspace("Other")
    state.auth.create_user(
        "outsider@example.com",
        PASSWORD,
        role="developer",
        workspace_id=other_workspace,
    )
    await client.post("/v1/ops/auth/logout", headers=headers)
    login = await client.post(
        "/v1/ops/auth/login",
        json={"email": "outsider@example.com", "password": PASSWORD},
    )
    assert login.status_code == 200, login.text
    outsider_headers = {"x-ops-csrf": login.json()["csrf"]}
    outsider_list = await client.get("/v1/ops/workflows")
    assert outsider_list.status_code == 200
    assert outsider_list.json()["workflows"] == []
    hidden = await client.get(f"/v1/ops/workflows/{workflow_id}")
    assert hidden.status_code == 404
    hidden_readiness = await client.get(f"/v1/ops/workflows/{workflow_id}/release-readiness")
    assert hidden_readiness.status_code == 404
    hidden_update = await client.post(
        f"/v1/ops/workflows/{workflow_id}/tasks",
        headers=outsider_headers,
        json={"title": "Cross workspace"},
    )
    assert hidden_update.status_code == 404
    hidden_delete = await client.delete(
        f"/v1/ops/workflows/{workflow_id}", headers=outsider_headers
    )
    assert hidden_delete.status_code == 404

    deleted = await client.get(f"/v1/ops/workflows/{workflow_id}")
    assert deleted.status_code == 404
