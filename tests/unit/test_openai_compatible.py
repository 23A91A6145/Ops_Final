from __future__ import annotations

import json
from pathlib import Path

import httpx
import pytest

from ops.config import ProviderConfig
from ops.providers.base import ChatMessage, ChatRequest, ProviderError
from ops.providers.openai_compatible import OpenAICompatibleProvider
from ops.secrets.store import SecretStore

FIXTURES = Path(__file__).parent.parent / "fixtures"


def _config() -> ProviderConfig:
    return ProviderConfig(
        enabled=True,
        kind="openai",
        base_url="https://example.test/v1",
        api_key_env="TEST_PROVIDER_KEY",
        models=["fixture-model"],
        tools=True,
        free=True,
        source_url="https://example.test",
    )


def _request() -> ChatRequest:
    return ChatRequest(
        model="fake/fixture-model",
        messages=[ChatMessage(role="user", content="Reply.")],
    )


async def test_chat_and_models_use_openai_shape(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("TEST_PROVIDER_KEY", "test-key")
    chat_payload = json.loads((FIXTURES / "openai_chat_response.json").read_text())
    seen_paths: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers["authorization"] == "Bearer test-key"
        seen_paths.append(request.url.path)
        if request.url.path == "/v1/models":
            return httpx.Response(
                200,
                json={
                    "data": [
                        {
                            "id": "fixture-model",
                            "capabilities": {"tools": {"supported": True}},
                            "limit": {"context": 8192},
                        }
                    ]
                },
            )
        return httpx.Response(
            200,
            json=chat_payload,
            headers={"x-ratelimit-remaining-requests": "7"},
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        provider = OpenAICompatibleProvider(
            "fake", _config(), SecretStore(tmp_path / "secrets"), client=client
        )
        models = await provider.list_models()
        response = await provider.chat(_request(), "fake/fixture-model")

    assert seen_paths == ["/v1/models", "/v1/chat/completions"]
    assert models[0].id == "fake/fixture-model"
    assert models[0].tools is True
    assert models[0].context_window == 8192
    assert response.provider == "fake"
    assert str(response.choices[0].message["content"]) == "Fixture answer."
    assert response.rate_limit and response.rate_limit["remaining_requests"] == 7


async def test_quota_error_is_classified(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("TEST_PROVIDER_KEY", "test-key")

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            429,
            json={"error": {"message": "quota exhausted"}},
            headers={"retry-after": "9"},
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        provider = OpenAICompatibleProvider(
            "fake", _config(), SecretStore(tmp_path / "secrets"), client=client
        )
        with pytest.raises(ProviderError) as exc_info:
            await provider.chat(_request(), "fake/fixture-model")

    assert exc_info.value.kind == "quota_exhausted"
    assert exc_info.value.retry_after == 9
    assert "quota exhausted" in exc_info.value.message


async def test_stream_parses_sse_chunks(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("TEST_PROVIDER_KEY", "test-key")
    chunks = json.loads((FIXTURES / "openai_stream_chunks.json").read_text())
    sse = "".join(f"data: {json.dumps(chunk)}\n\n" for chunk in chunks) + "data: [DONE]\n\n"

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, headers={"content-type": "text/event-stream"}, content=sse)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        provider = OpenAICompatibleProvider(
            "fake", _config(), SecretStore(tmp_path / "secrets"), client=client
        )
        output = [chunk async for chunk in provider.stream(_request(), "fake/fixture-model")]

    assert len(output) == len(chunks)
    assert output[-1].choices[0]["finish_reason"] == "stop"


async def test_capabilities_do_not_invent_unknown_model(tmp_path: Path) -> None:
    config = ProviderConfig(
        enabled=True,
        kind="openai",
        base_url="https://example.test/v1",
        models=[],
    )
    async with httpx.AsyncClient(transport=httpx.MockTransport(lambda request: None)) as client:
        provider = OpenAICompatibleProvider(
            "fake", config, SecretStore(tmp_path / "secrets"), client=client
        )
        assert provider.capabilities() == []
