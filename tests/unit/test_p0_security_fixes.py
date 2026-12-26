from __future__ import annotations

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from ops.config import AppConfig
from ops.gateway.app import create_app
from ops.gateway.state import GatewayState

PASSWORD = "correct horse battery staple"


async def _signup(client: AsyncClient, email: str = "owner@example.com") -> dict[str, str]:
    resp = await client.post("/v1/ops/auth/signup", json={"email": email, "password": PASSWORD})
    assert resp.status_code == 200, resp.text
    return {"x-ops-csrf": resp.json()["csrf"]}


@pytest_asyncio.fixture
async def auth_client(config: AppConfig) -> AsyncClient:
    config.auth.enabled = True
    config.auth.require_session_for_chat = True
    app = create_app(GatewayState(config))
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as c:
        yield c


@pytest.mark.asyncio
async def test_chat_completions_requires_session_when_auth_enabled(config: AppConfig) -> None:
    config.auth.enabled = True
    config.auth.require_session_for_chat = True
    app = create_app(GatewayState(config))
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as c:
        await _signup(c)
    async with AsyncClient(transport=transport, base_url="http://test") as c2:
        resp = await c2.post(
            "/v1/chat/completions",
            json={"model": "mock-model", "messages": [{"role": "user", "content": "hi"}]},
        )
    assert resp.status_code == 401
    assert resp.json()["error"]["code"] == "unauthorized"


@pytest.mark.asyncio
async def test_chat_completions_allows_authenticated_session(auth_client: AsyncClient) -> None:
    await _signup(auth_client)
    resp = await auth_client.post(
        "/v1/chat/completions",
        json={"model": "mock-model", "messages": [{"role": "user", "content": "hi"}]},
    )
    assert resp.status_code != 401


@pytest.mark.asyncio
async def test_chat_completions_can_be_explicitly_opened(config: AppConfig) -> None:
    config.auth.enabled = True
    config.auth.require_session_for_chat = False
    app = create_app(GatewayState(config))
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as c:
        await _signup(c)
    transport2 = ASGITransport(app=app)
    async with AsyncClient(transport=transport2, base_url="http://test") as c2:
        resp = await c2.post(
            "/v1/chat/completions",
            json={"model": "mock-model", "messages": [{"role": "user", "content": "hi"}]},
        )
        assert resp.status_code != 401


@pytest.mark.asyncio
async def test_chat_completions_open_before_first_user(config: AppConfig) -> None:
    config.auth.enabled = True
    config.auth.require_session_for_chat = True
    app = create_app(GatewayState(config))
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as c:
        resp = await c.post(
            "/v1/chat/completions",
            json={"model": "mock-model", "messages": [{"role": "user", "content": "hi"}]},
        )
        assert resp.status_code != 401


@pytest.mark.asyncio
async def test_chunked_body_over_limit_is_rejected(config: AppConfig) -> None:
    config.auth.enabled = False
    config.rate_limit.enabled = False
    app = create_app(GatewayState(config))
    transport = ASGITransport(app=app)

    async def big_body():
        chunk = b"a" * 65536
        for _ in range(40):
            yield chunk

    async with AsyncClient(transport=transport, base_url="http://test") as c:
        resp = await c.post(
            "/v1/ops/verify",
            headers={"content-type": "application/json"},
            content=big_body(),
        )
    assert resp.status_code == 413
    assert resp.json()["error"]["code"] == "body_too_large"
