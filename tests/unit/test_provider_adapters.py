from __future__ import annotations

from pathlib import Path

import httpx
import pytest

from ops.config import ProviderConfig
from ops.providers.anthropic import AnthropicProvider
from ops.providers.base import ChatMessage, ChatRequest, ProviderError
from ops.providers.gemini import GeminiProvider
from ops.secrets.store import SecretStore

FIXTURES = Path(__file__).parent / "fixtures"


def _anthropic_config() -> ProviderConfig:
    return ProviderConfig(
        enabled=True,
        kind="anthropic",
        base_url="https://api.anthropic.com",
        api_key_env="TEST_ANTHROPIC_KEY",
        models=["claude-3-haiku"],
        tools=True,
        free=False,
        source_url="https://anthropic.com",
    )


def _gemini_config() -> ProviderConfig:
    return ProviderConfig(
        enabled=True,
        kind="gemini",
        base_url="https://generativelanguage.googleapis.com",
        api_key_env="TEST_GEMINI_KEY",
        models=["gemini-1.5-flash"],
        tools=True,
        free=True,
        source_url="https://ai.google.dev",
    )


def _anthropic_request() -> ChatRequest:
    return ChatRequest(
        model="fake/claude-3-haiku",
        messages=[ChatMessage(role="user", content="Reply.")],
    )


def _gemini_request() -> ChatRequest:
    return ChatRequest(
        model="fake/gemini-1.5-flash",
        messages=[ChatMessage(role="user", content="Reply.")],
    )


async def test_anthropic_chat_and_models_use_anthropic_shape(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("TEST_ANTHROPIC_KEY", "sk-ant-test-key")
    chat_payload = {
        "id": "msg_01Test",
        "type": "message",
        "role": "assistant",
        "content": [{"type": "text", "text": "Fixture answer."}],
        "model": "claude-3-haiku",
        "stop_reason": "end_turn",
        "usage": {"input_tokens": 10, "output_tokens": 5},
    }
    seen_paths: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers["x-api-key"] == "sk-ant-test-key"
        assert request.headers["anthropic-version"] == "2023-06-01"
        seen_paths.append(request.url.path)
        if request.url.path == "/v1/models":
            return httpx.Response(
                200,
                json={
                    "data": [
                        {
                            "id": "claude-3-haiku",
                            "type": "model",
                        }
                    ]
                },
            )
        return httpx.Response(200, json=chat_payload)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        provider = AnthropicProvider(
            "fake", _anthropic_config(), SecretStore(tmp_path / "secrets"), client=client
        )
        models = await provider.list_models()
        response = await provider.chat(_anthropic_request(), "fake/claude-3-haiku")

    assert seen_paths == ["/v1/models", "/v1/messages"]
    assert models[0].id == "fake/claude-3-haiku"
    assert models[0].tools is True
    assert response.provider == "fake"
    assert str(response.choices[0].message["content"]) == "Fixture answer."


async def test_anthropic_auth_missing_key(tmp_path: Path) -> None:
    async with httpx.AsyncClient(
        transport=httpx.MockTransport(lambda _: httpx.Response(200))
    ) as client:
        provider = AnthropicProvider(
            "fake", _anthropic_config(), SecretStore(tmp_path / "secrets"), client=client
        )
        with pytest.raises(ProviderError) as exc_info:
            await provider.chat(_anthropic_request(), "fake/claude-3-haiku")
    assert exc_info.value.kind == "auth"
    assert exc_info.value.status_code == 401


async def test_gemini_chat_and_models_use_gemini_shape(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("TEST_GEMINI_KEY", "AIza-test-key")
    chat_payload = {
        "candidates": [
            {
                "content": {"parts": [{"text": "Fixture answer."}], "role": "model"},
                "finishReason": "STOP",
            }
        ],
        "usageMetadata": {"promptTokenCount": 8, "candidatesTokenCount": 4, "totalTokenCount": 12},
    }
    seen_paths: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        assert "key=AIza-test-key" in str(request.url)
        seen_paths.append(request.url.path)
        if request.url.path == "/v1beta/models":
            return httpx.Response(
                200,
                json={
                    "models": [
                        {"name": "models/gemini-1.5-flash", "displayName": "Gemini 1.5 Flash"}
                    ]
                },
            )
        return httpx.Response(200, json=chat_payload)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        provider = GeminiProvider(
            "fake", _gemini_config(), SecretStore(tmp_path / "secrets"), client=client
        )
        models = await provider.list_models()
        response = await provider.chat(_gemini_request(), "fake/gemini-1.5-flash")

    assert "/v1beta/models" in seen_paths
    assert any("generateContent" in p for p in seen_paths)
    assert models[0].id == "fake/gemini-1.5-flash"
    assert models[0].tools is True
    assert response.provider == "fake"
    assert str(response.choices[0].message["content"]) == "Fixture answer."


async def test_gemini_auth_missing_key(tmp_path: Path) -> None:
    async with httpx.AsyncClient(
        transport=httpx.MockTransport(lambda _: httpx.Response(200))
    ) as client:
        provider = GeminiProvider(
            "fake", _gemini_config(), SecretStore(tmp_path / "secrets"), client=client
        )
        with pytest.raises(ProviderError) as exc_info:
            await provider.chat(_gemini_request(), "fake/gemini-1.5-flash")
    assert exc_info.value.kind == "auth"
    assert exc_info.value.status_code == 401


async def test_registry_routes_by_kind(tmp_path: Path) -> None:
    from ops.config import AppConfig
    from ops.providers.registry import ProviderRegistry

    config = AppConfig()
    config.providers["anthropic-test"] = ProviderConfig(
        enabled=True,
        kind="anthropic",
        base_url="https://api.anthropic.com",
        api_key_env="TEST_REG_ANTHROPIC",
        models=["claude-3-haiku"],
    )
    config.providers["gemini-test"] = ProviderConfig(
        enabled=True,
        kind="gemini",
        base_url="https://generativelanguage.googleapis.com",
        api_key_env="TEST_REG_GEMINI",
        models=["gemini-1.5-flash"],
    )
    config.providers["openai-test"] = ProviderConfig(
        enabled=True,
        kind="openai",
        base_url="https://api.openai.com/v1",
        api_key_env="TEST_REG_OPENAI",
        models=["gpt-4"],
    )
    config.providers["openrouter-test"] = ProviderConfig(
        enabled=True,
        kind="openrouter",
        base_url="https://openrouter.ai/api/v1",
        api_key_env="TEST_REG_OPENROUTER",
        models=["anthropic/claude-3-haiku"],
    )
    config.providers["groq-test"] = ProviderConfig(
        enabled=True,
        kind="groq",
        base_url="https://api.groq.com/openai/v1",
        api_key_env="TEST_REG_GROQ",
        models=["llama-3.1-70b"],
    )
    config.providers["ollama-test"] = ProviderConfig(
        enabled=True,
        kind="ollama",
        base_url="http://localhost:11434/v1",
        models=["llama3"],
    )

    registry = ProviderRegistry(config, SecretStore(tmp_path / "secrets"))

    from ops.providers.anthropic import AnthropicProvider
    from ops.providers.gemini import GeminiProvider
    from ops.providers.groq import GroqProvider
    from ops.providers.ollama import OllamaProvider
    from ops.providers.openai_compatible import OpenAICompatibleProvider
    from ops.providers.openrouter import OpenRouterProvider

    assert isinstance(registry.get("anthropic-test"), AnthropicProvider)
    assert isinstance(registry.get("gemini-test"), GeminiProvider)
    assert isinstance(registry.get("openrouter-test"), OpenRouterProvider)
    assert isinstance(registry.get("groq-test"), GroqProvider)
    assert isinstance(registry.get("ollama-test"), OllamaProvider)
    assert isinstance(registry.get("openai-test"), OpenAICompatibleProvider)

    enabled = registry.enabled()
    assert "anthropic-test" in enabled
    assert "gemini-test" in enabled
    assert "openai-test" in enabled
    assert "openrouter-test" in enabled
    assert "groq-test" in enabled
    assert "ollama-test" in enabled
