"""Provider-backed model calls with deterministic failover across providers."""

from __future__ import annotations

import asyncio
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from ops.agents.base import AgentPrompt, ModelAnswer
from ops.providers.base import ChatMessage, ChatRequest, Provider, ProviderError
from ops.router.resilience import (
    RETRYABLE_KINDS,
    SAME_CANDIDATE_RETRYABLE,
    backoff_delay,
)

RETRYABLE = RETRYABLE_KINDS


@dataclass(frozen=True)
class ProviderTarget:
    provider: str
    model: str


def _message_text(message: dict[str, object]) -> str:
    content = message.get("content")
    if isinstance(content, str) and content:
        return content
    tool_calls = message.get("tool_calls")
    if isinstance(tool_calls, list) and tool_calls:
        import json

        return json.dumps({"tool_calls": tool_calls}, sort_keys=True)
    return ""


class ProviderModelCall:
    def __init__(self, provider: Provider, model: str) -> None:
        self.provider = provider
        self.model = model

    async def __call__(self, prompt: AgentPrompt) -> ModelAnswer:
        request = ChatRequest(
            model=self.model,
            messages=[
                ChatMessage(role="system", content=prompt.system),
                ChatMessage(role="user", content=prompt.user),
            ],
            temperature=0.0,
        )
        response = await self.provider.chat(request, self.model)
        message = response.choices[0].message if response.choices else {}
        return ModelAnswer(
            text=_message_text(message),
            provider=response.provider,
            model=response.provider_model,
            tokens=response.usage.total_tokens,
        )


class ResilientModelCall:
    """Try targets in order with bounded backoff; switch on retryable failures."""

    def __init__(
        self,
        targets: list[ProviderTarget],
        resolve: Callable[[str], Provider],
        *,
        max_retries: int = 2,
        backoff_base_seconds: float = 0.25,
        backoff_max_seconds: float = 2.0,
        sleeper: Callable[[float], Awaitable[None]] | None = None,
    ) -> None:
        if not targets:
            raise ValueError("at least one provider target is required")
        self.targets = targets
        self.resolve = resolve
        self.max_retries = max(0, int(max_retries))
        self.backoff_base_seconds = max(0.0, float(backoff_base_seconds))
        self.backoff_max_seconds = max(0.0, float(backoff_max_seconds))
        self.sleeper: Callable[[float], Awaitable[None]] = sleeper or asyncio.sleep
        self.switches: list[str] = []
        self.last_provider: str | None = None
        self.last_model: str | None = None
        self.last_error: str | None = None
        self.attempts = 0
        self.started_at = time.monotonic()

    async def __call__(self, prompt: AgentPrompt) -> ModelAnswer:
        for index, target in enumerate(self.targets):
            provider = self.resolve(target.provider)
            retries = 0
            while True:
                self.attempts += 1
                try:
                    answer = await ProviderModelCall(provider, target.model)(prompt)
                except ProviderError as exc:
                    self.last_error = f"{exc.provider}:{exc.kind}"
                    delay: float | None = None
                    if (
                        exc.kind in SAME_CANDIDATE_RETRYABLE
                        and exc.retry_after is None
                        and retries < self.max_retries
                    ):
                        delay = backoff_delay(
                            retries,
                            base_seconds=self.backoff_base_seconds,
                            max_seconds=self.backoff_max_seconds,
                        )
                        retries += 1
                    if delay is not None:
                        await self.sleeper(delay)
                        continue
                    if exc.kind in RETRYABLE_KINDS and index + 1 < len(self.targets):
                        self.switches.append(f"{exc.provider}/{target.model}:{exc.kind}")
                        break
                    raise
                self.last_provider = answer.provider
                self.last_model = answer.model
                return answer
        raise ProviderError("server_error", "all model targets failed", provider="ops")

    @property
    def elapsed_ms(self) -> float:
        return (time.monotonic() - self.started_at) * 1000
