from __future__ import annotations

import json
from pathlib import Path

import pytest
from httpx import ASGITransport, AsyncClient

from ops.config import AppConfig
from ops.gateway.app import create_app
from ops.gateway.state import GatewayState

FIXTURES = Path(__file__).parent.parent / "fixtures"


def _chat_payload(*, stream: bool = False) -> dict[str, object]:
    return {
        "model": "auto",
        "messages": [{"role": "user", "content": "Say OK."}],
        "stream": stream,
    }


async def test_health_and_models(client: AsyncClient) -> None:
    health = await client.get("/healthz")
    assert health.status_code == 200
    assert health.json()["status"] == "ok"
    assert health.json()["providers"] == ["mock"]

    models = await client.get("/v1/models")
    ids = [item["id"] for item in models.json()["data"]]
    assert {"auto", "private", "cheap", "fast"}.issubset(ids)
    assert "mock/strong" in ids


async def test_non_stream_chat_is_openai_compatible(client: AsyncClient) -> None:
    response = await client.post("/v1/chat/completions", json=_chat_payload())
    assert response.status_code == 200
    body = response.json()
    assert body["object"] == "chat.completion"
    assert body["choices"][0]["finish_reason"] == "stop"
    assert body["ops"]["provider"] == "mock"
    assert response.headers["x-ops-model"].startswith("mock/")
    assert "x-ops-reason" in response.headers


async def test_invalid_request_returns_openai_error(client: AsyncClient) -> None:
    response = await client.post(
        "/v1/chat/completions",
        json={"model": "auto", "messages": []},
    )
    assert response.status_code == 400
    assert response.json()["error"]["type"] == "invalid_request_error"


async def test_streaming_chat_emits_sse_and_done(client: AsyncClient) -> None:
    async with client.stream(
        "POST", "/v1/chat/completions", json=_chat_payload(stream=True)
    ) as response:
        assert response.status_code == 200
        assert response.headers["content-type"].startswith("text/event-stream")
        lines = [line async for line in response.aiter_lines()]
    assert any("chat.completion.chunk" in line for line in lines)
    assert any("[DONE]" in line for line in lines)
    assert response.headers["x-ops-model"].startswith("mock/")


async def test_tool_call_request_keeps_function_shape(client: AsyncClient) -> None:
    payload = json.loads((FIXTURES / "opencode_tool_call_request.json").read_text())
    response = await client.post("/v1/chat/completions", json=payload)
    assert response.status_code == 200
    choice = response.json()["choices"][0]
    assert choice["finish_reason"] == "tool_calls"
    call = choice["message"]["tool_calls"][0]
    assert call["type"] == "function"
    assert call["function"]["name"] == "edit_file"
    assert json.loads(call["function"]["arguments"])["ok"] is True


async def test_fallback_switches_model_after_rate_limit(
    dual_mock_state: GatewayState,
) -> None:
    dual_mock_state.registry.force_mock_error("rate_limit")
    app = create_app(dual_mock_state)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post("/v1/chat/completions", json=_chat_payload())

    assert response.status_code == 200
    body = response.json()
    assert body["ops"]["switches"]
    assert "rate_limit" in body["ops"]["switches"][0]
    assert response.headers["x-ops-model"] != body["ops"]["switches"][0].split(":", 1)[0]


async def test_chat_request_writes_explain_record(client: AsyncClient, config: AppConfig) -> None:
    response = await client.post("/v1/chat/completions", json=_chat_payload())
    assert response.status_code == 200
    assert response.headers["x-ops-task"] == "unknown"
    path = Path(config.storage.explain_log)
    records = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    assert len(records) == 1
    assert records[0]["requested_model"] == "auto"
    assert records[0]["selected"]["provider"] == "mock"
    assert records[0]["candidates"]


async def test_logs_do_not_contain_secrets(
    client: AsyncClient,
    capsys: pytest.CaptureFixture[str],
) -> None:
    await client.post(
        "/v1/chat/completions",
        json=_chat_payload(),
        headers={"authorization": "Bearer sk-should-not-log"},
    )
    captured = capsys.readouterr()
    assert "sk-should-not-log" not in captured.err
    assert '"event":"chat_request"' in captured.err
