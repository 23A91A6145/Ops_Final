from __future__ import annotations

import json
from pathlib import Path

from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from ops.gateway.app import create_app
from ops.gateway.state import GatewayState


async def _client(state: GatewayState) -> AsyncClient:
    app = create_app(state)
    transport = ASGITransport(app=app)
    return AsyncClient(transport=transport, base_url="http://test")


async def test_corrupt_decision_line_is_ignored(app: FastAPI, client: AsyncClient) -> None:
    state: GatewayState = app.state.gateway
    state.decisions.path.write_text(
        '{"selected": {"model": "mock/strong"}}\nnot-json\n', encoding="utf-8"
    )
    signup = await client.post(
        "/v1/ops/auth/signup",
        json={"email": "admin@example.com", "password": "correct horse battery staple"},
    )
    assert signup.status_code == 200
    analytics = await client.get("/v1/ops/analytics")
    assert analytics.status_code == 200
    assert analytics.json()["is_estimate"] is True


async def test_429_storm_returns_helpful_error(dual_mock_state: GatewayState) -> None:
    for name in ("mock", "mock2"):
        for _ in range(20):
            dual_mock_state.registry.get(name).force_error("rate_limit")
    async with await _client(dual_mock_state) as client:
        response = await client.post(
            "/v1/chat/completions",
            json={"model": "auto", "messages": [{"role": "user", "content": "hello"}]},
        )
    assert response.status_code in {429, 502, 503}
    body = response.json()
    assert "error" in body
    assert body["error"]["message"]
    assert body["error"]["code"]


async def test_resume_does_not_duplicate_raw_rows(tmp_path: Path) -> None:
    path = tmp_path / "raw.jsonl"
    path.write_text(json.dumps({"task_id": "a", "model": "m", "trial": 1}) + "\n", encoding="utf-8")
    from ops.eval.matrix import _existing_keys

    assert _existing_keys(path) == {("a", "m", 1)}
    path.write_text(
        path.read_text(encoding="utf-8") + json.dumps({"task_id": "a", "model": "m", "trial": 1}),
        encoding="utf-8",
    )
    assert len(path.read_text(encoding="utf-8").splitlines()) == 2
    assert _existing_keys(path) == {("a", "m", 1)}
