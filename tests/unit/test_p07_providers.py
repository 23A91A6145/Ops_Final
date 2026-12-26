from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi import FastAPI
from httpx import AsyncClient

from ops.config import ProviderConfig
from ops.gateway.state import GatewayState
from ops.providers.base import ChatRequest, ProviderError
from ops.providers.capabilities import Capability, provider_capabilities
from ops.providers.openai_compatible import OpenAICompatibleProvider
from ops.secrets.store import SecretStore

FIXTURES = Path(__file__).parent.parent / "fixtures"
PASSWORD = "correct horse battery staple"
EMAIL = "admin@example.com"


def _config(**overrides: Any) -> ProviderConfig:
    values: dict[str, Any] = {
        "enabled": True,
        "kind": "openai",
        "base_url": "https://example.test/v1",
        "api_key_env": "TEST_PROVIDER_KEY",
        "models": ["fixture-model"],
        "tools": True,
        "free": True,
        "source_url": "https://example.test",
    }
    values.update(overrides)
    return ProviderConfig(**values)


def _request(model: str = "fake/fixture-model", **extra: Any) -> ChatRequest:
    payload: dict[str, Any] = {
        "model": model,
        "messages": [{"role": "user", "content": "Reply."}],
    }
    payload.update(extra)
    return ChatRequest.model_validate(payload)


async def _signup(client: AsyncClient) -> str:
    response = await client.post("/v1/ops/auth/signup", json={"email": EMAIL, "password": PASSWORD})
    assert response.status_code == 200, response.text
    return str(response.json()["csrf"])


def test_capability_flags_are_explicit_and_config_is_ssrf_checked() -> None:
    config = _config(stream=False, tools=True, context_window=8192)
    flags = provider_capabilities(config)
    assert set(flags) == {capability.value for capability in Capability}
    assert flags["chat"] is True
    assert flags["stream"] is False
    assert flags["tools"] is True
    assert flags["json"] is False
    assert flags["long_context"] is True
    assert flags["model_discovery"] is True
    assert flags["health"] is True

    for blocked in (
        "http://169.254.169.254/latest",
        "file:///etc/passwd",
        "http://user:pass@example.test/v1",
    ):
        with pytest.raises(ValueError):
            _config(base_url=blocked)


async def test_openai_adapter_rejects_undeclared_capabilities_before_network(
    tmp_path: Path,
) -> None:
    calls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request.url.path)
        return httpx.Response(500, json={"error": {"message": "must not be called"}})

    config = _config(
        tools=False,
        stream=False,
        structured_output=False,
        vision=False,
        reasoning=False,
        api_key_env=None,
    )
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        provider = OpenAICompatibleProvider(
            "fake", config, SecretStore(tmp_path / "secrets"), client=client
        )
        cases = [
            _request(tools=[{"type": "function", "function": {"name": "edit_file"}}]),
            _request(response_format={"type": "json_object"}),
            _request(
                messages=[
                    {
                        "role": "user",
                        "content": [
                            {
                                "type": "image_url",
                                "image_url": {"url": "https://example.test/a.png"},
                            }
                        ],
                    }
                ]
            ),
            _request(reasoning_effort="high"),
        ]
        for request in cases:
            with pytest.raises(ProviderError) as exc_info:
                await provider.chat(request, "fake/fixture-model")
            assert exc_info.value.kind == "unsupported_capability"
            assert exc_info.value.status_code == 400
            assert "does not support" in exc_info.value.message

        with pytest.raises(ProviderError) as stream_error:
            _ = [chunk async for chunk in provider.stream(_request(), "fake/fixture-model")]
        assert stream_error.value.kind == "unsupported_capability"
        assert "stream" in stream_error.value.message

    assert calls == []


async def test_openai_adapter_passes_declared_structured_output_and_rejects_model_tools(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("TEST_PROVIDER_KEY", "test-key")
    seen: list[dict[str, Any]] = []
    chat_calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal chat_calls
        if request.url.path == "/v1/models":
            return httpx.Response(
                200,
                json={
                    "data": [
                        {
                            "id": "fixture-model",
                            "capabilities": {"tools": {"supported": False}},
                            "limit": {"context": 8192},
                        }
                    ]
                },
            )
        chat_calls += 1
        seen.append(json.loads(request.content))
        return httpx.Response(
            200, json=json.loads((FIXTURES / "openai_chat_response.json").read_text())
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        provider = OpenAICompatibleProvider(
            "fake",
            _config(tools=True, structured_output=True),
            SecretStore(tmp_path / "secrets"),
            client=client,
        )
        models = await provider.list_models()
        response = await provider.chat(
            _request(response_format={"type": "json_object"}), "fake/fixture-model"
        )
        assert response.id
        assert seen[0]["response_format"] == {"type": "json_object"}

        assert models[0].tools is False
        capability_flags = provider.capability_flags(models[0])
        assert capability_flags["tools"] is False
        with pytest.raises(ProviderError) as exc_info:
            await provider.chat(
                _request(tools=[{"type": "function", "function": {"name": "edit_file"}}]),
                "fake/fixture-model",
            )
        assert exc_info.value.kind == "unsupported_capability"

    assert chat_calls == 1


async def test_provider_errors_redact_credentials_and_malformed_json_is_mapped(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    secret = "sk-verysecret-123456"
    monkeypatch.setenv("TEST_PROVIDER_KEY", secret)

    def auth_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            401,
            json={"error": {"message": f"bad key {secret} with Bearer {secret}"}},
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(auth_handler)) as client:
        provider = OpenAICompatibleProvider(
            "fake", _config(), SecretStore(tmp_path / "secrets"), client=client
        )
        with pytest.raises(ProviderError) as exc_info:
            await provider.chat(_request(), "fake/fixture-model")
        assert exc_info.value.kind == "auth"
        assert secret not in exc_info.value.message
        assert secret not in exc_info.value.public_message()
        assert "[redacted]" in exc_info.value.message
        assert secret not in json.dumps(provider.health())

    def malformed_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=b"not-json", headers={"content-type": "text/plain"})

    async with httpx.AsyncClient(transport=httpx.MockTransport(malformed_handler)) as client:
        provider = OpenAICompatibleProvider(
            "fake", _config(), SecretStore(tmp_path / "secrets"), client=client
        )
        with pytest.raises(ProviderError) as exc_info:
            await provider.chat(_request(), "fake/fixture-model")
        assert exc_info.value.kind == "server"
        assert "invalid JSON" in exc_info.value.message


async def test_runtime_provider_settings_reject_ssrf_and_never_echo_keys(
    client: AsyncClient, app: FastAPI, monkeypatch: pytest.MonkeyPatch
) -> None:
    csrf = await _signup(client)
    state: GatewayState = app.state.gateway
    before = state.config.providers["ollama"].base_url

    rejected = await client.put(
        "/v1/ops/studio/settings",
        headers={"x-ops-csrf": csrf},
        json={"providers": {"ollama": {"base_url": "http://169.254.169.254/latest"}}},
    )
    assert rejected.status_code == 422
    assert rejected.json()["error"]["code"] == "invalid_base_url"
    assert state.config.providers["ollama"].base_url == before

    def unavailable(*args: object, **kwargs: object) -> None:
        raise RuntimeError("no keyring")

    monkeypatch.setenv("OPS_KEYSTORE_PASSWORD", "test-password")
    monkeypatch.setattr("keyring.set_password", unavailable)
    monkeypatch.setattr("keyring.get_password", unavailable)
    monkeypatch.setattr("keyring.delete_password", unavailable)
    secret = "sk-runtime-secret-123456"

    updated = await client.put(
        "/v1/ops/studio/settings",
        headers={"x-ops-csrf": csrf},
        json={"providers": {"ollama": {"api_key": secret}}},
    )
    assert updated.status_code == 200, updated.text
    assert secret not in updated.text
    row = next(item for item in updated.json()["providers"] if item["id"] == "ollama")
    assert row["key_present"] is True
    assert "api_key" not in row

    settings = await client.get("/v1/ops/studio/settings")
    assert secret not in settings.text
    assert (
        next(item for item in settings.json()["providers"] if item["id"] == "ollama")["key_present"]
        is True
    )


async def test_models_api_exposes_capabilities_and_live_probe_is_separate(
    client: AsyncClient, app: FastAPI
) -> None:
    raw_models = await client.get("/v1/models")
    assert raw_models.status_code == 200
    items = {item["id"]: item for item in raw_models.json()["data"]}
    assert items["mock/mid"]["capabilities"]["tools"] is True
    assert items["mock/weak"]["capabilities"]["tools"] is False
    assert items["mock/mid"]["capabilities"]["json"] is False
    assert set(items["mock/mid"]["capabilities"]) == {capability.value for capability in Capability}

    csrf = await _signup(client)
    api_models = await client.get("/api/v1/models")
    assert api_models.status_code == 200
    api_items = {item["id"]: item for item in api_models.json()["items"]}
    assert api_items["mock/mid"]["capabilities"]["chat"] is True
    assert api_items["mock/mid"]["capabilities"]["tools"] is True

    providers = await client.get("/api/v1/providers")
    assert providers.status_code == 200
    mock_provider = next(item for item in providers.json()["items"] if item["id"] == "mock")
    assert mock_provider["capabilities"]["model_discovery"] is True

    config_check = await client.post(
        "/v1/ops/studio/providers/mock/test", headers={"x-ops-csrf": csrf}, json={}
    )
    assert config_check.status_code == 200
    assert config_check.json()["checked"] == "configuration"
    assert config_check.json()["live"] is False

    state: GatewayState = app.state.gateway
    probe = await client.post(
        "/v1/ops/studio/providers/mock/probe", headers={"x-ops-csrf": csrf}, json={}
    )
    assert probe.status_code == 200, probe.text
    payload = probe.json()
    assert payload["checked"] == "live"
    assert payload["live"] is True
    assert payload["status"] == "ok"
    assert payload["model_count"] == 3
    assert state.catalog.count() == 3
    assert "api_key" not in probe.text

    disabled = await client.post(
        "/v1/ops/studio/providers/ollama/probe", headers={"x-ops-csrf": csrf}, json={}
    )
    assert disabled.status_code == 409
    assert disabled.json()["error"]["code"] == "provider_disabled"


def test_capabilities_cover_mock_model_context_flags() -> None:
    from ops.providers.mock import MockProvider

    provider = MockProvider()
    mid = next(model for model in provider.capabilities() if model.id == "mock/mid")
    weak = next(model for model in provider.capabilities() if model.id == "mock/weak")
    assert provider.capability_flags(mid)["tools"] is True
    assert provider.capability_flags(weak)["tools"] is False
    assert provider.capability_flags(mid)["long_context"] is True
    assert provider.health()["live"] is True


async def test_openai_adapter_classifies_errors_and_timeouts(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("TEST_PROVIDER_KEY", "sk-contract-secret-123456")
    modes: list[int | Exception] = [
        429,
        401,
        403,
        400,
        500,
        408,
        httpx.ConnectError("connection failed"),
        httpx.ReadTimeout("read timed out"),
    ]
    expected = [
        "rate_limit",
        "auth",
        "auth",
        "invalid",
        "server",
        "timeout",
        "server",
        "timeout",
    ]

    def handler(request: httpx.Request) -> httpx.Response:
        mode = modes.pop(0)
        if isinstance(mode, Exception):
            raise mode
        if mode == 429:
            return httpx.Response(mode, json={"error": {"message": "slow down"}})
        return httpx.Response(
            mode,
            json={"error": {"message": f"upstream {mode} Bearer sk-contract-secret-123456"}},
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        provider = OpenAICompatibleProvider(
            "fake", _config(), SecretStore(tmp_path / "secrets"), client=client
        )
        for kind in expected:
            with pytest.raises(ProviderError) as exc_info:
                await provider.chat(_request(), "fake/fixture-model")
            assert exc_info.value.kind == kind
            assert "sk-contract-secret-123456" not in exc_info.value.public_message()

    assert modes == []


async def test_provider_secret_replacement_and_removal_are_write_only(
    client: AsyncClient, app: FastAPI, monkeypatch: pytest.MonkeyPatch
) -> None:
    csrf = await _signup(client)
    state: GatewayState = app.state.gateway
    monkeypatch.setenv("OPS_KEYSTORE_PASSWORD", "test-password")
    monkeypatch.delenv("OLLAMA_API_KEY", raising=False)
    monkeypatch.setattr("keyring.set_password", lambda *args: (_ for _ in ()).throw(RuntimeError()))
    monkeypatch.setattr("keyring.get_password", lambda *args: None)
    monkeypatch.setattr(
        "keyring.delete_password", lambda *args: (_ for _ in ()).throw(RuntimeError())
    )
    first = "sk-first-provider-secret"
    second = "sk-second-provider-secret"

    for secret in (first, second):
        response = await client.put(
            "/v1/ops/studio/settings",
            headers={"x-ops-csrf": csrf},
            json={"providers": {"ollama": {"api_key": secret}}},
        )
        assert response.status_code == 200, response.text
        assert secret not in response.text
        row = next(item for item in response.json()["providers"] if item["id"] == "ollama")
        assert row["key_present"] is True
        assert state.secrets.get("ollama") == secret

    removed = await client.put(
        "/v1/ops/studio/settings",
        headers={"x-ops-csrf": csrf},
        json={"providers": {"ollama": {"remove_key": True}}},
    )
    assert removed.status_code == 200, removed.text
    assert removed.json()["settings"].get("providers") is None
    row = next(item for item in removed.json()["providers"] if item["id"] == "ollama")
    assert row["key_present"] is False
    assert state.secrets.get("ollama") is None
    assert first not in removed.text and second not in removed.text
