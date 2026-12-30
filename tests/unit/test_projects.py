from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

import pytest
from fastapi import FastAPI
from httpx import AsyncClient

from ops.config import AppConfig
from ops.gateway.state import GatewayState

PASSWORD = "correct horse battery staple"
ADMIN = "admin@example.com"


async def _signup(client: AsyncClient, email: str = ADMIN) -> tuple[str, dict]:
    response = await client.post("/v1/ops/auth/signup", json={"email": email, "password": PASSWORD})
    assert response.status_code == 200, response.text
    payload = response.json()
    return str(payload["csrf"]), payload["user"]


async def _login(client: AsyncClient, email: str) -> str:
    response = await client.post("/v1/ops/auth/login", json={"email": email, "password": PASSWORD})
    assert response.status_code == 200, response.text
    return str(response.json()["csrf"])


async def test_project_lifecycle_rbac_audit_and_api_v1(
    client: AsyncClient, app: FastAPI, config: AppConfig
) -> None:
    state: GatewayState = app.state.gateway
    state.config.auth.enabled = True

    assert (await client.get("/v1/ops/projects")).status_code == 200
    csrf, owner = await _signup(client)
    headers = {"x-ops-csrf": csrf}
    workspace_id = owner["workspace_id"]

    created = await client.post(
        "/v1/ops/projects",
        headers=headers,
        json={"name": "Alpha", "root": "alpha", "description": "first project"},
    )
    assert created.status_code == 200, created.text
    project = created.json()["project"]
    project_id = project["id"]
    assert project["name"] == "Alpha"
    assert project["status"] == "active"
    assert project["description"] == "first project"
    assert project["workspace_id"] == workspace_id
    assert project["root_path"] == str((Path(config.tasks.workspace_root) / "alpha").resolve())
    assert (Path(config.tasks.workspace_root) / "alpha").is_dir()

    missing_csrf = await client.post("/v1/ops/projects", json={"name": "NoCsrf", "root": "nocsrf"})
    assert missing_csrf.status_code == 403

    duplicate = await client.post(
        "/v1/ops/projects", headers=headers, json={"name": "Dup", "root": "alpha"}
    )
    assert duplicate.status_code == 409
    assert duplicate.json()["error"]["code"] == "project_conflict"

    escaped = await client.post(
        "/v1/ops/projects", headers=headers, json={"name": "Escape", "root": "../escape"}
    )
    assert escaped.status_code == 422
    assert escaped.json()["error"]["code"] == "invalid_project"

    listed = await client.get("/v1/ops/projects")
    assert listed.status_code == 200
    assert [row["id"] for row in listed.json()["projects"]] == [project_id]

    fetched = await client.get(f"/v1/ops/projects/{project_id}")
    assert fetched.status_code == 200
    assert fetched.json()["project"]["name"] == "Alpha"

    overview = await client.get(f"/v1/ops/projects/{project_id}/overview")
    assert overview.status_code == 200, overview.text
    body = overview.json()
    assert body["project"]["id"] == project_id
    assert body["tasks"]["count"] == 0
    assert body["memory"]["stats"]["entries"] == 0
    assert body["workflows"]["count"] == 0
    assert any(event["action"] == "project.create" for event in body["activity"])

    renamed = await client.patch(
        f"/v1/ops/projects/{project_id}",
        headers=headers,
        json={"name": "Alpha Renamed", "description": "updated"},
    )
    assert renamed.status_code == 200, renamed.text
    assert renamed.json()["project"]["name"] == "Alpha Renamed"
    assert renamed.json()["project"]["description"] == "updated"

    viewer = state.auth.create_user(
        "viewer@example.com", PASSWORD, role="viewer", workspace_id=workspace_id
    )
    assert viewer.role == "viewer"
    viewer_csrf = await _login(client, "viewer@example.com")
    assert (await client.get("/v1/ops/projects")).status_code == 200
    forbidden = await client.post(
        "/v1/ops/projects",
        headers={"x-ops-csrf": viewer_csrf},
        json={"name": "Viewer", "root": "viewer"},
    )
    assert forbidden.status_code == 403
    viewer_delete = await client.delete(
        f"/v1/ops/projects/{project_id}", headers={"x-ops-csrf": viewer_csrf}
    )
    assert viewer_delete.status_code == 403

    developer = state.auth.create_user(
        "dev@example.com", PASSWORD, role="developer", workspace_id=workspace_id
    )
    assert developer.role == "developer"
    dev_csrf = await _login(client, "dev@example.com")
    dev_delete = await client.delete(
        f"/v1/ops/projects/{project_id}", headers={"x-ops-csrf": dev_csrf}
    )
    assert dev_delete.status_code == 403
    archived = await client.post(
        f"/v1/ops/projects/{project_id}/archive", headers={"x-ops-csrf": dev_csrf}
    )
    assert archived.status_code == 200
    assert archived.json()["project"]["status"] == "archived"
    assert (await client.get("/v1/ops/projects")).json()["count"] == 0
    assert (await client.get("/v1/ops/projects?include_archived=true")).json()["count"] == 1

    other_ws = state.auth.create_workspace("Other workspace")
    state.auth.create_user("outsider@example.com", PASSWORD, role="owner", workspace_id=other_ws)
    outsider_csrf = await _login(client, "outsider@example.com")
    assert (await client.get(f"/v1/ops/projects/{project_id}")).status_code == 404
    assert (
        await client.post(
            f"/v1/ops/projects/{project_id}/archive",
            headers={"x-ops-csrf": outsider_csrf},
        )
    ).status_code == 404
    assert (await client.get("/v1/ops/projects")).json()["count"] == 0

    owner_csrf = await _login(client, ADMIN)
    headers = {"x-ops-csrf": owner_csrf}
    restored = await client.post(f"/v1/ops/projects/{project_id}/restore", headers=headers)
    assert restored.status_code == 200
    assert restored.json()["project"]["status"] == "active"

    api_headers = {**headers, "Idempotency-Key": "project-key-1"}
    api_created = await client.post(
        "/api/v1/projects",
        headers=api_headers,
        json={"name": "Beta", "root": "beta"},
    )
    assert api_created.status_code == 201, api_created.text
    beta = api_created.json()
    replayed = await client.post(
        "/api/v1/projects",
        headers=api_headers,
        json={"name": "Beta", "root": "beta"},
    )
    assert replayed.status_code == 201
    assert replayed.json()["id"] == beta["id"]
    assert replayed.headers["idempotency-replayed"] == "true"
    conflict = await client.post(
        "/api/v1/projects",
        headers=api_headers,
        json={"name": "Different", "root": "beta"},
    )
    assert conflict.status_code == 409
    assert conflict.json()["type"].endswith("/idempotency_conflict")

    api_patched = await client.patch(
        f"/api/v1/projects/{beta['id']}",
        headers={**headers, "Idempotency-Key": "project-patch-1"},
        json={"name": "Beta Two"},
    )
    assert api_patched.status_code == 200
    assert api_patched.json()["name"] == "Beta Two"
    api_archived = await client.post(f"/api/v1/projects/{beta['id']}/archive", headers=headers)
    assert api_archived.status_code == 200
    api_restored = await client.post(f"/api/v1/projects/{beta['id']}/restore", headers=headers)
    assert api_restored.status_code == 200
    api_deleted = await client.delete(f"/api/v1/projects/{beta['id']}", headers=headers)
    assert api_deleted.status_code == 200
    assert api_deleted.json()["files_preserved"] is True
    assert (Path(config.tasks.workspace_root) / "beta").is_dir()
    assert (await client.get(f"/api/v1/projects/{beta['id']}")).status_code == 404

    deleted = await client.delete(f"/v1/ops/projects/{project_id}", headers=headers)
    assert deleted.status_code == 200
    assert deleted.json()["deleted"] is True
    assert (Path(config.tasks.workspace_root) / "alpha").is_dir()

    actions = {event["action"] for event in state.auth.audit_events(workspace_id)}
    assert {
        "project.create",
        "project.update",
        "project.archive",
        "project.restore",
        "project.delete",
    } <= actions


async def test_project_import_local_repository(client: AsyncClient, config: AppConfig) -> None:
    if shutil.which("git") is None:
        pytest.skip("git is unavailable")
    csrf, _ = await _signup(client)
    headers = {"x-ops-csrf": csrf}
    source = Path(config.tasks.workspace_root) / "source_repo"
    source.mkdir(parents=True)
    env = {
        **os.environ,
        "GIT_AUTHOR_NAME": "Ops Test",
        "GIT_AUTHOR_EMAIL": "ops@example.com",
        "GIT_COMMITTER_NAME": "Ops Test",
        "GIT_COMMITTER_EMAIL": "ops@example.com",
    }
    subprocess.run(["git", "init", "-b", "main", str(source)], check=True, env=env)
    (source / "README.md").write_text("# Imported\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(source), "add", "."], check=True, env=env)
    subprocess.run(["git", "-C", str(source), "commit", "-m", "initial"], check=True, env=env)
    imported = await client.post(
        "/v1/ops/projects/import",
        headers=headers,
        json={
            "url": source.resolve().as_uri(),
            "target": "imported",
            "name": "Imported Repo",
        },
    )
    assert imported.status_code == 200, imported.text
    body = imported.json()
    project = body["project"]
    assert project["name"] == "Imported Repo"
    assert project["repo_url"] == source.resolve().as_uri()
    assert project["root_path"] == str((Path(config.tasks.workspace_root) / "imported").resolve())
    assert body["import"]["imported"] is True
    assert (Path(project["root_path"]) / "README.md").read_text(encoding="utf-8") == "# Imported\n"

    rejection = await client.post(
        "/v1/ops/projects/import",
        headers=headers,
        json={"url": "https://user:secret@example.com/repo.git", "target": "bad"},
    )
    assert rejection.status_code == 422
    assert rejection.json()["error"]["code"] == "invalid_project"


async def test_legacy_task_roots_appear_and_archive_promotes(
    client: AsyncClient, app: FastAPI, config: AppConfig
) -> None:
    csrf, _ = await _signup(client)
    headers = {"x-ops-csrf": csrf}
    legacy_root = Path(config.tasks.workspace_root) / "legacy"
    legacy_root.mkdir()
    task = await client.post(
        "/v1/ops/tasks",
        headers=headers,
        json={"text": "legacy task", "project_root": "legacy"},
    )
    assert task.status_code == 200, task.text

    listed = await client.get("/api/v1/projects")
    assert listed.status_code == 200
    items = listed.json()["items"]
    assert len(items) == 1
    legacy_id = items[0]["id"]
    assert items[0]["root_path"] == str(legacy_root.resolve())

    archived = await client.post(f"/v1/ops/projects/{legacy_id}/archive", headers=headers)
    assert archived.status_code == 200
    assert archived.json()["project"]["status"] == "archived"
    assert (await client.get("/api/v1/projects")).json()["total"] == 0
    restored = await client.post(f"/v1/ops/projects/{legacy_id}/restore", headers=headers)
    assert restored.status_code == 200
    assert (await client.get("/api/v1/projects")).json()["total"] == 1
