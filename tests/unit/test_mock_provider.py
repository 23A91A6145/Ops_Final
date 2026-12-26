from __future__ import annotations

import pytest

from ops.providers.base import ChatMessage, ChatRequest, ProviderError
from ops.providers.mock import MockProvider


def _request(*, tools: bool = False) -> ChatRequest:
    return ChatRequest(
        model="auto",
        messages=[ChatMessage(role="user", content="Add a health endpoint.")],
        tools=[{"type": "function", "function": {"name": "edit_file"}}] if tools else None,
    )


async def test_mock_chat_returns_openai_compatible_message() -> None:
    provider = MockProvider()
    response = await provider.chat(_request(), "mock/mid")
    assert response.provider == "mock"
    assert response.provider_model == "mock/mid"
    assert response.choices[0].finish_reason == "stop"
    assert "Mock answer" in str(response.choices[0].message["content"])
    assert response.usage.total_tokens > 0


async def test_mock_tool_call() -> None:
    provider = MockProvider()
    response = await provider.chat(_request(tools=True), "mock/mid")
    assert response.choices[0].finish_reason == "tool_calls"
    calls = response.choices[0].message["tool_calls"]
    assert calls[0]["function"]["name"] == "edit_file"


async def test_mock_rejects_tools_on_weak_model() -> None:
    provider = MockProvider()
    with pytest.raises(ProviderError) as exc_info:
        await provider.chat(_request(tools=True), "mock/weak")
    assert exc_info.value.kind == "unsupported_capability"
    assert "tools" in exc_info.value.message


async def test_mock_injected_rate_limit() -> None:
    provider = MockProvider()
    provider.force_error("rate_limit")
    with pytest.raises(ProviderError) as exc_info:
        await provider.chat(_request(), "mock/mid")
    assert exc_info.value.kind == "rate_limit"
    assert exc_info.value.retry_after == 1


async def test_mock_stream_tool_call_is_fragmented() -> None:
    provider = MockProvider()
    chunks = [chunk async for chunk in provider.stream(_request(tools=True), "mock/mid")]
    assert any(
        chunk.choices and chunk.choices[0].get("finish_reason") == "tool_calls" for chunk in chunks
    )
    assert any(
        chunk.choices and chunk.choices[0].get("delta", {}).get("tool_calls") for chunk in chunks
    )
