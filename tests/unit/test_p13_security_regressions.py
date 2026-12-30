from __future__ import annotations

from pathlib import Path

import pytest
from fastapi import FastAPI
from httpx import AsyncClient

from ops.gateway.state import GatewayState

PASSWORD = "correct horse battery staple"


async def _signup(client: AsyncClient, email: str) -> tuple[str, str]:
    response = await client.post("/v1/ops/auth/signup", json={"email": email, "password": PASSWORD})
    assert response.status_code == 200, response.text
    body = response.json()
    return str(body["csrf"]), str(body["user"]["workspace_id"])


async def _login(client: AsyncClient, email: str) -> str:
    response = await client.post("/v1/ops/auth/login", json={"email": email, "password": PASSWORD})
    assert response.status_code == 200, response.text
    return str(response.json()["csrf"])


@pytest.mark.asyncio
async def test_workflows_require_auth_csrf_and_are_workspace_isolated(
    app: FastAPI, client: AsyncClient, config, tmp_path: Path
) -> None:
    state: GatewayState = app.state.gateway
    state.config.auth.enabled = True
    project = tmp_path / "project"
    project.mkdir()

    assert (await client.get("/v1/ops/workflows")).status_code == 200
    owner_csrf, _ = await _signup(client, "owner@example.com")
    client.cookies.clear()
    assert (await client.get("/v1/ops/workflows")).status_code == 401
    owner_csrf = await _login(client, "owner@example.com")
    member = state.auth.create_user("member@example.com", PASSWORD, role="developer")
    member_csrf = await _login(client, "member@example.com")

    missing_csrf = await client.post(
        "/v1/ops/workflows",
        json={"title": "P13", "goal": "secure", "root": str(project)},
    )
    assert missing_csrf.status_code == 403
    assert missing_csrf.json()["error"]["code"] == "csrf_failed"

    created = await client.post(
        "/v1/ops/workflows",
        headers={"x-ops-csrf": member_csrf},
        json={"title": "P13", "goal": "secure", "root": str(project)},
    )
    assert created.status_code == 200, created.text
    workflow_id = created.json()["workflow"]["workflow_id"]

    listed = await client.get("/v1/ops/workflows")
    assert listed.status_code == 200
    assert [item["workflow_id"] for item in listed.json()["workflows"]] == [workflow_id]

    # different workspace cannot read or mutate
    other_ws = state.auth.create_workspace("Other workspace")
    state.auth.create_user("outsider@example.com", PASSWORD, role="owner", workspace_id=other_ws)
    outsider_csrf = await _login(client, "outsider@example.com")
    outsider_get = await client.get(f"/v1/ops/workflows/{workflow_id}")
    assert outsider_get.status_code == 404

    outsider_mutate = await client.post(
        f"/v1/ops/workflows/{workflow_id}/tasks",
        headers={"x-ops-csrf": outsider_csrf},
        json={"title": "steal"},
    )
    assert outsider_mutate.status_code == 404

    # log back in as owner for remaining same-workspace assertions
    owner_csrf = await _login(client, "owner@example.com")
    invalid = await client.post(
        f"/v1/ops/workflows/{workflow_id}/tasks",
        headers={"x-ops-csrf": owner_csrf},
        json={"title": "bad", "stage": "nope"},
    )
    assert invalid.status_code == 422
    assert invalid.json()["error"]["code"] == "invalid_workflow"

    owner_list = await client.get("/v1/ops/workflows")
    assert owner_list.status_code == 200
    assert [item["workflow_id"] for item in owner_list.json()["workflows"]] == [workflow_id]

    bad_delete = await client.delete(f"/v1/ops/workflows/{workflow_id}")
    assert bad_delete.status_code == 403
    ok_delete = await client.delete(
        f"/v1/ops/workflows/{workflow_id}", headers={"x-ops-csrf": owner_csrf}
    )
    assert ok_delete.status_code == 200
    assert (await client.get(f"/v1/ops/workflows/{workflow_id}")).status_code == 404

    # avoid unused warning for created member object
    assert member.email == "member@example.com"


@pytest.mark.asyncio
async def test_workflow_release_readiness_is_planning_only_and_gate_conflicts(
    app: FastAPI, client: AsyncClient, config, tmp_path: Path
) -> None:
    state: GatewayState = app.state.gateway
    state.config.auth.enabled = True
    project = tmp_path / "project"
    project.mkdir()

    csrf, _ = await _signup(client, "owner2@example.com")
    created = await client.post(
        "/v1/ops/workflows",
        headers={"x-ops-csrf": csrf},
        json={"title": "Release", "goal": "plan only", "root": str(project)},
    )
    assert created.status_code == 200
    workflow_id = created.json()["workflow"]["workflow_id"]

    readiness = await client.get(f"/v1/ops/workflows/{workflow_id}/release-readiness")
    assert readiness.status_code == 200
    body = readiness.json()
    assert body["deployment_executed"] is False
    assert body["mode"] == "planning_config_check_only"
    assert body["ready_for_release_planning"] is False
    assert body["blockers"]

    gate = await client.post(
        f"/v1/ops/workflows/{workflow_id}/gates",
        headers={"x-ops-csrf": csrf},
        json={"name": "release", "risk": "high", "summary": "ship?"},
    )
    assert gate.status_code == 200
    gate_id = gate.json()["gate"]["gate_id"]

    first = await client.post(
        f"/v1/ops/workflows/{workflow_id}/gates/{gate_id}/decision",
        headers={"x-ops-csrf": csrf},
        json={"decision": "approve", "note": "ok"},
    )
    assert first.status_code == 200
    assert first.json()["gate"]["state"] == "approved"

    conflict = await client.post(
        f"/v1/ops/workflows/{workflow_id}/gates/{gate_id}/decision",
        headers={"x-ops-csrf": csrf},
        json={"decision": "reject", "note": "late"},
    )
    assert conflict.status_code == 409
    assert conflict.json()["error"]["code"] == "workflow_conflict"


@pytest.mark.asyncio
async def test_workflow_persists_across_gateway_restart_api(tmp_path: Path, config) -> None:
    from httpx import ASGITransport, AsyncClient

    from ops.gateway.app import create_app

    config.storage.memory = str(tmp_path / "memory")
    config.storage.sqlite = str(tmp_path / "ops.db")
    config.storage.auth = str(tmp_path / "auth.db")
    config.server.password = None
    config.auth.enabled = False
    project = tmp_path / "project"
    project.mkdir()

    state = GatewayState(config)
    app = create_app(state)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        created = await client.post(
            "/v1/ops/workflows",
            json={"title": "Persist me", "goal": "survive restart", "root": str(project)},
        )
        assert created.status_code == 200, created.text
        workflow_id = created.json()["workflow"]["workflow_id"]
        task = await client.post(
            f"/v1/ops/workflows/{workflow_id}/tasks",
            json={"title": "keep", "stage": "planning", "status": "todo"},
        )
        assert task.status_code == 200

    restarted = GatewayState(config)
    app2 = create_app(restarted)
    async with AsyncClient(transport=ASGITransport(app=app2), base_url="http://test") as client:
        listed = await client.get("/v1/ops/workflows")
        assert listed.status_code == 200
        assert any(item["workflow_id"] == workflow_id for item in listed.json()["workflows"])
        detail = await client.get(f"/v1/ops/workflows/{workflow_id}")
        assert detail.status_code == 200
        body = detail.json()
        assert body["workflow"]["title"] == "Persist me"
        assert body["tasks"][0]["title"] == "keep"


@pytest.mark.asyncio
async def test_workflow_api_handles_concurrent_creates(
    app: FastAPI, client: AsyncClient, config, tmp_path: Path
) -> None:
    import asyncio

    state: GatewayState = app.state.gateway
    state.config.auth.enabled = True
    project = tmp_path / "project"
    project.mkdir()
    csrf, _ = await _signup(client, "owner3@example.com")

    async def create(i: int):
        return await client.post(
            "/v1/ops/workflows",
            headers={"x-ops-csrf": csrf},
            json={"title": f"wf-{i}", "goal": "concurrent", "root": str(project)},
        )

    responses = await asyncio.gather(*(create(i) for i in range(10)))
    assert all(r.status_code == 200 for r in responses)
    ids = {r.json()["workflow"]["workflow_id"] for r in responses}
    assert len(ids) == 10
    listed = await client.get("/v1/ops/workflows")
    assert listed.status_code == 200
    assert listed.json()["count"] == 10


@pytest.mark.asyncio
async def test_memory_requires_auth_csrf_and_rejects_invalid_scope(
    app: FastAPI, client: AsyncClient, config, tmp_path: Path
) -> None:
    state: GatewayState = app.state.gateway
    state.config.auth.enabled = True
    project = tmp_path / "project"
    project.mkdir()

    first_run = await client.get("/v1/ops/memory/entries", params={"root": str(project)})
    assert first_run.status_code == 200
    csrf, _ = await _signup(client, "owner@example.com")
    client.cookies.clear()
    unauth = await client.get("/v1/ops/memory/entries", params={"root": str(project)})
    assert unauth.status_code == 401
    login = await client.post(
        "/v1/ops/auth/login", json={"email": "owner@example.com", "password": PASSWORD}
    )
    assert login.status_code == 200
    csrf = str(login.json()["csrf"])

    missing_csrf = await client.post(
        "/v1/ops/memory/entries",
        json={"root": str(project), "content": "remember", "kind": "note"},
    )
    assert missing_csrf.status_code == 403

    bad = await client.post(
        "/v1/ops/memory/entries",
        headers={"x-ops-csrf": csrf},
        json={"root": str(project), "content": "policy", "kind": "policy"},
    )
    assert bad.status_code == 422
    assert bad.json()["error"]["code"] == "invalid_memory_entry"

    outside = Path("/tmp/ops-p13-outside")
    outside.mkdir(exist_ok=True)
    forbidden = await client.get("/v1/ops/memory/entries", params={"root": str(outside)})
    assert forbidden.status_code == 400
    assert forbidden.json()["error"]["code"] == "invalid_project_root"
