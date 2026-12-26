from __future__ import annotations

from fastapi import FastAPI
from httpx import AsyncClient

PASSWORD = "correct horse battery staple"
EMAIL = "owner@example.com"


async def _signup(client: AsyncClient) -> str:
    response = await client.post("/v1/ops/auth/signup", json={"email": EMAIL, "password": PASSWORD})
    assert response.status_code == 200, response.text
    return str(response.json()["csrf"])


async def test_account_export_requires_auth_and_includes_scoped_data(
    client: AsyncClient, app: FastAPI
) -> None:
    assert (await client.get("/v1/ops/account/export")).status_code == 401
    csrf = await _signup(client)
    headers = {"x-ops-csrf": csrf}

    project = await client.post(
        "/v1/ops/projects",
        headers=headers,
        json={"name": "Export Project", "root": "export-proj", "description": "demo"},
    )
    assert project.status_code == 200, project.text
    task = await client.post(
        "/v1/ops/tasks",
        headers=headers,
        json={"text": "Export task", "project_root": "export-proj"},
    )
    assert task.status_code == 200, task.text
    workflow = await client.post(
        "/v1/ops/workflows",
        headers=headers,
        json={"title": "Export workflow", "goal": "goal", "root": "export-proj"},
    )
    assert workflow.status_code == 200, workflow.text
    memory = await client.post(
        "/v1/ops/memory/entries",
        headers=headers,
        json={
            "root": "export-proj",
            "content": "remember export me",
            "kind": "note",
            "source": "user",
            "tags": ["export"],
        },
    )
    assert memory.status_code == 200, memory.text

    state = app.state.gateway
    other_workspace = state.auth.create_workspace("Other team")
    state.projects.create_project(
        workspace_id=other_workspace,
        user_id=None,
        name="Other workspace secret",
        root="other-secret",
    )

    exported = await client.get("/v1/ops/account/export")
    assert exported.status_code == 200, exported.text
    payload = exported.json()
    assert payload["schema"] == "ops.account-export.v1"
    assert payload["account"]["email"] == EMAIL
    assert payload["preferences"]["settings"]["telemetry_opt_in"] is False
    assert any(item["name"] == "Export Project" for item in payload["projects"])
    assert not any(item["name"] == "Other workspace secret" for item in payload["projects"])
    assert any(item["text"] == "Export task" for item in payload["tasks"])
    assert any(item["workflow"]["title"] == "Export workflow" for item in payload["workflows"])
    assert any(item["content"] == "remember export me" for item in payload["memory_entries"])

    text = exported.text
    assert "Other workspace secret" not in text
    assert "password_hash" not in text
    assert "session_token" not in text
    assert "api_key" not in text
    assert payload["redactions"]
