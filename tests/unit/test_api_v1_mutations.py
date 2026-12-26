from __future__ import annotations

from fastapi import FastAPI
from httpx import AsyncClient

from ops.gateway.state import GatewayState

PASSWORD = "correct horse battery staple"
EMAIL = "admin@example.com"


async def _signup(client: AsyncClient) -> tuple[str, dict]:
    response = await client.post("/v1/ops/auth/signup", json={"email": EMAIL, "password": PASSWORD})
    assert response.status_code == 200, response.text
    payload = response.json()
    return str(payload["csrf"]), payload["user"]


async def test_api_v1_runs_write_csrf_idempotency_and_scope(
    client: AsyncClient, app: FastAPI
) -> None:
    state: GatewayState = app.state.gateway
    no_auth = await client.post("/api/v1/runs", json={"text": "before login"})
    assert no_auth.status_code == 401
    assert no_auth.json()["type"].endswith("/unauthorized")

    csrf, owner = await _signup(client)
    headers = {"x-ops-csrf": csrf, "Idempotency-Key": "run-key-1"}
    missing_csrf = await client.post(
        "/api/v1/runs",
        headers={"Idempotency-Key": "run-key-1"},
        json={"text": "no csrf"},
    )
    assert missing_csrf.status_code == 403
    assert missing_csrf.json()["type"].endswith("/forbidden")

    body = {"text": "create a bounded task", "project_root": "."}
    created = await client.post("/api/v1/runs", headers=headers, json=body)
    assert created.status_code == 201, created.text
    run = created.json()
    assert run["workspace_id"] == owner["workspace_id"]
    assert run["user_id"] == owner["id"]
    assert run["text"] == "create a bounded task"
    assert created.headers.get("idempotency-replayed") is None

    replayed = await client.post("/api/v1/runs", headers=headers, json=body)
    assert replayed.status_code == 201
    assert replayed.json()["task_id"] == run["task_id"]
    assert replayed.headers["idempotency-replayed"] == "true"

    runs = await client.get("/api/v1/runs")
    assert runs.status_code == 200
    assert runs.json()["total"] == 1
    fetched = await client.get(f"/api/v1/runs/{run['task_id']}")
    assert fetched.status_code == 200
    assert fetched.json()["task_id"] == run["task_id"]

    conflict = await client.post(
        "/api/v1/runs",
        headers=headers,
        json={"text": "different request with same key"},
    )
    assert conflict.status_code == 409
    assert conflict.json()["type"].endswith("/idempotency_conflict")

    invalid = await client.post(
        "/api/v1/runs",
        headers={"x-ops-csrf": csrf},
        json={"text": "   "},
    )
    assert invalid.status_code == 422
    assert invalid.json()["type"].endswith("/invalid_run")

    bad_key = await client.post(
        "/api/v1/runs",
        headers={"x-ops-csrf": csrf, "Idempotency-Key": "x" * 256},
        json={"text": "too long key"},
    )
    assert bad_key.status_code == 400
    assert bad_key.json()["type"].endswith("/invalid_idempotency_key")

    other_workspace = state.auth.create_workspace("Other workspace")
    state.auth.create_user(
        "other@example.com", PASSWORD, role="owner", workspace_id=other_workspace
    )
    await client.post("/v1/ops/auth/logout", headers={"x-ops-csrf": csrf}, json={})
    login = await client.post(
        "/v1/ops/auth/login", json={"email": "other@example.com", "password": PASSWORD}
    )
    assert login.status_code == 200
    assert (await client.get(f"/api/v1/runs/{run['task_id']}")).status_code == 404
    assert (await client.post("/api/v1/runs", headers=headers, json=body)).status_code == 403


async def test_api_v1_approval_decision_idempotency_and_conflicts(
    client: AsyncClient, app: FastAPI
) -> None:
    state: GatewayState = app.state.gateway
    csrf, owner = await _signup(client)
    workspace_id = owner["workspace_id"]
    approval = state.approvals.create(
        session_id="approval-session",
        run_id="approval-run",
        step_index=0,
        action="apply_patch",
        risk="high",
        summary="edit a file",
        diff="--- a/x\n+++ b/x\n",
        payload={"actions": [{"path": "x"}]},
        user_id=owner["id"],
        workspace_id=workspace_id,
    )
    headers = {"x-ops-csrf": csrf, "Idempotency-Key": "approval-key-1"}
    path = f"/api/v1/approvals/{approval.approval_id}/decision"
    missing_csrf = await client.post(
        path, headers={"Idempotency-Key": "approval-key-1"}, json={"decision": "approve"}
    )
    assert missing_csrf.status_code == 403
    assert missing_csrf.json()["type"].endswith("/forbidden")

    invalid = await client.post(
        path,
        headers={"x-ops-csrf": csrf, "Idempotency-Key": "approval-invalid"},
        json={"decision": "maybe"},
    )
    assert invalid.status_code == 422
    assert invalid.json()["type"].endswith("/invalid_decision")
    assert state.approvals.get(approval.approval_id, workspace_id=workspace_id).state == "pending"

    decided = await client.post(
        path, headers=headers, json={"decision": "approve", "note": "looks safe"}
    )
    assert decided.status_code == 200, decided.text
    body = decided.json()
    assert body["state"] == "approved"
    assert body["decided_by"] == EMAIL
    assert body["note"] == "looks safe"
    assert body["resume_required"] is True

    replayed = await client.post(
        path, headers=headers, json={"decision": "approve", "note": "looks safe"}
    )
    assert replayed.status_code == 200
    assert replayed.json() == body
    assert replayed.headers["idempotency-replayed"] == "true"

    key_conflict = await client.post(
        path, headers=headers, json={"decision": "reject", "note": "changed"}
    )
    assert key_conflict.status_code == 409
    assert key_conflict.json()["type"].endswith("/idempotency_conflict")

    already = await client.post(
        path,
        headers={"x-ops-csrf": csrf, "Idempotency-Key": "approval-key-2"},
        json={"decision": "reject"},
    )
    assert already.status_code == 409
    assert already.json()["type"].endswith("/approval_conflict")

    missing = await client.post(
        "/api/v1/approvals/appr-missing/decision",
        headers={"x-ops-csrf": csrf},
        json={"decision": "approve"},
    )
    assert missing.status_code == 404
    assert missing.json()["type"].endswith("/not_found")

    other_workspace = state.auth.create_workspace("Other workspace")
    state.auth.create_user(
        "other2@example.com", PASSWORD, role="owner", workspace_id=other_workspace
    )
    foreign = state.approvals.create(
        session_id="other-session",
        run_id="other-run",
        step_index=0,
        action="apply_patch",
        risk="high",
        summary="other",
        diff="",
        user_id="other-user",
        workspace_id=other_workspace,
    )
    await client.post("/v1/ops/auth/logout", headers={"x-ops-csrf": csrf}, json={})
    login = await client.post(
        "/v1/ops/auth/login", json={"email": "other2@example.com", "password": PASSWORD}
    )
    assert login.status_code == 200
    cross = await client.post(
        f"/api/v1/approvals/{approval.approval_id}/decision",
        headers={"x-ops-csrf": login.json()["csrf"]},
        json={"decision": "approve"},
    )
    assert cross.status_code == 404
    assert cross.json()["type"].endswith("/not_found")
    assert state.approvals.get(foreign.approval_id, workspace_id=other_workspace).state == "pending"
