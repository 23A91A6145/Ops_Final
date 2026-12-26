from __future__ import annotations

from httpx import ASGITransport, AsyncClient

from ops.config import AppConfig
from ops.gateway.app import create_app
from ops.gateway.state import GatewayState

PASSWORD = "correct horse battery staple"


async def _signup(client: AsyncClient) -> tuple[str, dict]:
    response = await client.post(
        "/v1/ops/auth/signup",
        json={"email": "admin@example.com", "password": PASSWORD},
    )
    assert response.status_code == 200, response.text
    payload = response.json()
    return str(payload["csrf"]), payload["user"]


async def test_studio_controls_and_actions_survive_restart(
    client: AsyncClient, config: AppConfig
) -> None:
    csrf, owner = await _signup(client)
    headers = {"x-ops-csrf": csrf}
    paused = await client.post(
        "/v1/ops/studio/actions",
        headers=headers,
        json={"session_id": "persisted-session", "action": "pause"},
    )
    assert paused.status_code == 200, paused.text
    pinned = await client.post(
        "/v1/ops/studio/actions",
        headers=headers,
        json={
            "session_id": "persisted-session",
            "action": "pin",
            "model": "mock/strong",
        },
    )
    assert pinned.status_code == 200, pinned.text

    restarted = GatewayState(config)
    try:
        restarted_app = create_app(restarted)
        transport = ASGITransport(app=restarted_app)
        async with AsyncClient(transport=transport, base_url="http://test") as fresh:
            login = await fresh.post(
                "/v1/ops/auth/login",
                json={"email": "admin@example.com", "password": PASSWORD},
            )
            assert login.status_code == 200, login.text
            status = await fresh.get("/v1/ops/status?session_id=persisted-session")
            assert status.status_code == 200
            body = status.json()
            assert body["paused"] is True
            assert body["pinned_model"] == "mock/strong"

            actions = await fresh.get("/v1/ops/studio/actions")
            assert actions.status_code == 200
            events = actions.json()["actions"]
            assert [event["action"] for event in events] == ["pause", "pin"]
            assert all(event["workspace_id"] == owner["workspace_id"] for event in events)
    finally:
        restarted.close()


async def test_force_switch_is_consumed_once_and_unpin_persists(
    client: AsyncClient, config: AppConfig
) -> None:
    csrf, _ = await _signup(client)
    headers = {"x-ops-csrf": csrf}
    forced = await client.post(
        "/v1/ops/studio/actions",
        headers=headers,
        json={
            "session_id": "forced-session",
            "action": "force-switch",
            "model": "mock/strong",
        },
    )
    assert forced.status_code == 200, forced.text
    first = await client.post(
        "/v1/chat/completions",
        json={
            "model": "auto",
            "messages": [{"role": "user", "content": "hello"}],
            "ops": {"session_id": "forced-session"},
        },
    )
    assert first.status_code == 200, first.text
    assert first.headers["x-ops-model"] == "mock/strong"

    restarted = GatewayState(config)
    try:
        assert not any("force_switch" in control for control in restarted.studio_controls.values())
    finally:
        restarted.close()

    pin = await client.post(
        "/v1/ops/studio/actions",
        headers=headers,
        json={"session_id": "forced-session", "action": "pin", "model": "mock/weak"},
    )
    assert pin.status_code == 200, pin.text
    unpin = await client.post(
        "/v1/ops/studio/actions",
        headers=headers,
        json={"session_id": "forced-session", "action": "unpin"},
    )
    assert unpin.status_code == 200, unpin.text
    assert unpin.json()["control"] == {}
    status = await client.get("/v1/ops/status?session_id=forced-session")
    assert status.json()["pinned_model"] is None
