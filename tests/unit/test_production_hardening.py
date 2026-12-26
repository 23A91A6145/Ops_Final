from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI
from httpx import AsyncClient

PASSWORD = "correct horse battery staple"
EMAIL = "admin@example.com"
CHAT = {"model": "auto", "messages": [{"role": "user", "content": "hello"}]}


async def test_host_and_origin_guard(client: AsyncClient) -> None:
    blocked = await client.get("/v1/ops/status", headers={"host": "evil.example"})
    assert blocked.status_code == 400
    assert blocked.json()["error"]["code"] == "origin_not_allowed"

    health = await client.get("/healthz", headers={"host": "evil.example"})
    assert health.status_code == 200

    cross_origin = await client.post(
        "/v1/chat/completions",
        json=CHAT,
        headers={"origin": "http://evil.example"},
    )
    assert cross_origin.status_code == 400
    assert cross_origin.json()["error"]["code"] == "origin_not_allowed"

    same_origin = await client.post(
        "/v1/chat/completions",
        json=CHAT,
        headers={"origin": "http://test"},
    )
    assert same_origin.status_code == 200


async def test_remote_auth_policy_is_not_inferred_from_bind_host(
    client: AsyncClient, app: FastAPI
) -> None:
    state = app.state.gateway
    state.config.server.password = "proxy-secret"
    local_without_auth = await client.get("/v1/ops/status")
    assert local_without_auth.status_code == 401
    local_with_auth = await client.get("/v1/ops/status", auth=("ops", "proxy-secret"))
    assert local_with_auth.status_code == 200

    state.config.server.password = None
    proxied = await client.get("/v1/ops/status", headers={"x-forwarded-for": "203.0.113.9"})
    assert proxied.status_code == 403
    assert proxied.json()["error"]["code"] == "remote_password_required"


async def test_sensitive_routes_require_session_after_setup(
    client: AsyncClient, tmp_path: Path
) -> None:
    signup = await client.post(
        "/v1/ops/auth/signup",
        json={"email": EMAIL, "password": PASSWORD},
    )
    assert signup.status_code == 200
    csrf = str(signup.json()["csrf"])

    missing_csrf = await client.post(
        "/v1/ops/tasks",
        json={"text": "Inspect retry", "project_root": str(tmp_path)},
    )
    assert missing_csrf.status_code == 403
    assert missing_csrf.json()["error"]["code"] == "csrf_failed"

    created = await client.post(
        "/v1/ops/tasks",
        headers={"x-ops-csrf": csrf},
        json={"text": "Inspect retry", "project_root": str(tmp_path)},
    )
    assert created.status_code == 200

    client.cookies.clear()
    unauthorized = await client.get("/v1/ops/files")
    assert unauthorized.status_code == 401
    assert unauthorized.json()["error"]["code"] == "unauthorized"

    decisions = await client.get("/v1/ops/decisions")
    assert decisions.status_code == 200
