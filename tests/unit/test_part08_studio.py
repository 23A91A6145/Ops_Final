from __future__ import annotations

import json

from fastapi import FastAPI
from httpx import AsyncClient

from ops.config import AppConfig
from ops.gateway.app import create_app
from ops.gateway.state import GatewayState, studio_consent_key

PASSWORD = "correct horse battery staple"
EMAIL = "admin@example.com"


async def _signup(client: AsyncClient) -> str:
    response = await client.post("/v1/ops/auth/signup", json={"email": EMAIL, "password": PASSWORD})
    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["user"]["email"] == EMAIL
    assert payload["user"]["is_admin"] is True
    assert payload["csrf"]
    return str(payload["csrf"])


async def test_studio_requires_auth_and_signup_only_once(client: AsyncClient) -> None:
    status = await client.get("/v1/ops/auth/status")
    assert status.status_code == 200
    assert status.json()["signed_in"] is False
    assert status.json()["has_users"] is False

    first_run = await client.get("/v1/ops/studio/dashboard")
    assert first_run.status_code == 200

    await _signup(client)
    second = await client.post(
        "/v1/ops/auth/signup", json={"email": "other@example.com", "password": PASSWORD}
    )
    assert second.status_code == 403
    assert second.json()["error"]["code"] == "setup_already_completed"

    client.cookies.clear()
    protected = await client.get("/v1/ops/studio/dashboard")
    assert protected.status_code == 401
    assert protected.json()["error"]["code"] == "unauthorized"
    relogin = await client.post(
        "/v1/ops/auth/login", json={"email": EMAIL, "password": PASSWORD}
    )
    assert relogin.status_code == 200

    session = await client.get("/v1/ops/auth/session")
    assert session.status_code == 200
    assert session.json()["user"]["email"] == EMAIL
    assert session.json()["onboarding"]["completed"] is False


async def test_login_logout_and_csrf(client: AsyncClient) -> None:
    csrf = await _signup(client)
    missing = await client.put("/v1/ops/studio/settings", json={"theme": "light"})
    assert missing.status_code == 403
    assert missing.json()["error"]["code"] == "csrf_failed"

    saved = await client.put(
        "/v1/ops/studio/settings",
        headers={"x-ops-csrf": csrf},
        json={"theme": "light"},
    )
    assert saved.status_code == 200
    assert saved.json()["settings"]["theme"] == "light"

    logged_out = await client.post("/v1/ops/auth/logout", headers={"x-ops-csrf": csrf}, json={})
    assert logged_out.status_code == 200
    assert (await client.get("/v1/ops/studio/dashboard")).status_code == 401

    bad = await client.post(
        "/v1/ops/auth/login", json={"email": EMAIL, "password": "wrong password"}
    )
    assert bad.status_code == 401
    good = await client.post("/v1/ops/auth/login", json={"email": EMAIL, "password": PASSWORD})
    assert good.status_code == 200
    assert good.json()["user"]["email"] == EMAIL


async def test_dashboard_onboarding_settings_and_actions(client: AsyncClient, app: FastAPI) -> None:
    csrf = await _signup(client)
    state: GatewayState = app.state.gateway
    dashboard = await client.get("/v1/ops/studio/dashboard")
    assert dashboard.status_code == 200
    payload = dashboard.json()
    assert payload["is_estimate"] is True
    assert payload["onboarding"]["completed"] is False
    mock_provider = next(provider for provider in payload["providers"] if provider["id"] == "mock")
    assert mock_provider["key_required"] is False
    assert isinstance(payload["quotas"], list)

    onboarding_get = await client.get("/v1/ops/studio/onboarding")
    assert onboarding_get.status_code == 200, onboarding_get.text
    assert onboarding_get.json()["onboarding"]["completed"] is False

    onboarding = await client.put(
        "/v1/ops/studio/onboarding",
        headers={"x-ops-csrf": csrf},
        json={
            "mode": "ask_before_paid",
            "provider": "mock",
            "agent": "opencode",
            "completed": True,
        },
    )
    assert onboarding.status_code == 200
    assert onboarding.json()["onboarding"]["completed"] is True
    assert state.cost_gate.mode.value == "ask_before_paid"

    settings = await client.put(
        "/v1/ops/studio/settings",
        headers={"x-ops-csrf": csrf},
        json={
            "mode": "ask_before_paid",
            "daily_cap_usd": 2.5,
            "theme": "light",
            "private_patterns": [".ops/**", "*.pem"],
            "telemetry_opt_in": True,
        },
    )
    assert settings.status_code == 200
    assert settings.json()["gate"]["daily_cap_usd"] == 2.5
    assert state.config.privacy.private_patterns == [".ops/**", "*.pem"]
    assert state.auth.settings()["theme"] == "light"

    provider_check = await client.post(
        "/v1/ops/studio/providers/mock/test", headers={"x-ops-csrf": csrf}, json={}
    )
    assert provider_check.status_code == 200
    assert provider_check.json()["checked"] == "configuration"

    paused = await client.post(
        "/v1/ops/studio/actions",
        headers={"x-ops-csrf": csrf},
        json={"session_id": "studio-live", "action": "pause"},
    )
    assert paused.status_code == 200
    blocked = await client.post(
        "/v1/chat/completions",
        json={
            "model": "auto",
            "messages": [{"role": "user", "content": "hello"}],
            "ops": {"session_id": "studio-live"},
        },
    )
    assert blocked.status_code == 409
    assert blocked.json()["error"]["code"] == "session_paused"

    await client.post(
        "/v1/ops/studio/actions",
        headers={"x-ops-csrf": csrf},
        json={"session_id": "studio-live", "action": "resume"},
    )
    pinned = await client.post(
        "/v1/ops/studio/actions",
        headers={"x-ops-csrf": csrf},
        json={"session_id": "studio-live", "action": "pin", "model": "mock/weak"},
    )
    assert pinned.status_code == 200
    response = await client.post(
        "/v1/chat/completions",
        json={
            "model": "auto",
            "messages": [{"role": "user", "content": "hello"}],
            "ops": {"session_id": "studio-live"},
        },
    )
    assert response.status_code == 200
    assert response.headers["x-ops-model"] == "mock/weak"

    consent = await client.post(
        "/v1/ops/studio/actions",
        headers={"x-ops-csrf": csrf},
        json={"session_id": "studio-live", "action": "approve-paid"},
    )
    assert consent.status_code == 200
    consent_key = studio_consent_key(state.auth.default_workspace_id(), "studio-live")
    assert state.cost_gate.has_consent(consent_key)


async def test_reports_and_live_events(client: AsyncClient) -> None:
    await _signup(client)
    reports = await client.get("/v1/ops/studio/reports?days=7")
    assert reports.status_code == 200
    payload = reports.json()
    assert payload["is_estimate"] is True
    assert payload["calibration"]["method"] == "platt"
    assert len(payload["calibration"]["bins"]) == 10
    assert "forecasts" in payload
    assert "provenance" in payload

    events = await client.get("/v1/ops/events?once=1")
    assert events.status_code == 200
    assert events.headers["content-type"].startswith("text/event-stream")
    assert "data:" in events.text
    data_line = next(line for line in events.text.splitlines() if line.startswith("data: "))
    event = json.loads(data_line.removeprefix("data: "))
    assert event["type"] == "snapshot"
    assert event["data"]["is_estimate"] is True


async def test_studio_static_app_is_served(client: AsyncClient) -> None:
    index = await client.get("/app/")
    assert index.status_code == 200
    assert "text/html" in index.headers["content-type"]
    assert "Ops Studio" in index.text

    fallback = await client.get("/app/dashboard")
    assert fallback.status_code == 200
    assert "Ops Studio" in fallback.text


async def test_auth_can_be_disabled(config: AppConfig) -> None:
    config.auth.enabled = False
    app = create_app(GatewayState(config))
    from httpx import ASGITransport

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        dashboard = await client.get("/v1/ops/studio/dashboard")
        assert dashboard.status_code == 200
        assert dashboard.json()["user"] is None
