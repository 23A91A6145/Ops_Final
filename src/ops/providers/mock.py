from __future__ import annotations

import asyncio
import json
import random
import time
from collections.abc import AsyncGenerator, Awaitable, Callable
from datetime import UTC, datetime
from typing import Any

from ops.providers.base import (
    ChatChoice,
    ChatChunk,
    ChatRequest,
    ChatResponse,
    ErrorKind,
    ModelInfo,
    ProviderError,
    Usage,
)
from ops.providers.capabilities import (
    Capability,
    capability_flags,
    ensure_capabilities,
    required_request_capabilities,
)

SleepFunc = Callable[[float], Awaitable[None]]

_STATUS = {
    ErrorKind.AUTH: 401,
    ErrorKind.INVALID: 400,
    ErrorKind.UNSUPPORTED: 400,
    ErrorKind.RATE_LIMIT: 429,
    ErrorKind.QUOTA_EXHAUSTED: 429,
    ErrorKind.TIMEOUT: 408,
    ErrorKind.SERVER: 500,
    ErrorKind.UNKNOWN: 502,
}


class MockProvider:
    def __init__(
        self,
        *,
        provider_id: str = "mock",
        seed: int = 7,
        latency_ms: float = 0.0,
        failure_rate: float = 0.0,
        fail_queue: list[str] | None = None,
        sleep: SleepFunc | None = None,
        models: list[ModelInfo] | None = None,
    ) -> None:
        self.provider_id = provider_id
        self.random = random.Random(seed)
        self.latency_ms = latency_ms
        self.failure_rate = failure_rate
        self.fail_queue: list[str] = list(fail_queue or [])
        self.sleep = sleep or asyncio.sleep
        self.models = models or self._default_models()
        self.calls: list[str] = []
        self.failures: list[str] = []
        self.limits: dict[str, dict[str, int]] = {}
        self._call_index: dict[Any, dict[str, Any]] = {}

    @property
    def provider_id(self) -> str:
        return self._provider_id

    @provider_id.setter
    def provider_id(self, value: str) -> None:
        self._provider_id = value

    def _default_models(self) -> list[ModelInfo]:
        return [
            ModelInfo(
                id=f"{self.provider_id}/weak",
                provider=self.provider_id,
                context_window=2048,
                tools=False,
                free=True,
                quality=0.25,
                latency_ms=5.0,
                source_url="tests/fixtures/mock_provider_models.json",
            ),
            ModelInfo(
                id=f"{self.provider_id}/mid",
                provider=self.provider_id,
                context_window=8192,
                tools=True,
                free=True,
                quality=0.65,
                latency_ms=15.0,
                source_url="tests/fixtures/mock_provider_models.json",
            ),
            ModelInfo(
                id=f"{self.provider_id}/strong",
                provider=self.provider_id,
                context_window=32768,
                tools=True,
                free=True,
                quality=0.95,
                latency_ms=30.0,
                source_url="tests/fixtures/mock_provider_models.json",
            ),
        ]

    def capabilities(self) -> list[ModelInfo]:
        return list(self.models)

    def capability_flags(self, model: ModelInfo | None = None) -> dict[str, bool]:
        flags = capability_flags(tools=True)
        if model is not None:
            flags[Capability.TOOLS.value] = bool(flags[Capability.TOOLS.value] and model.tools)
            flags[Capability.LONG_CONTEXT.value] = model.context_window is not None
        return flags

    def health(self) -> dict[str, Any]:
        return {
            "provider": self.provider_id,
            "status": "ok",
            "live": True,
            "base_url": None,
            "free": True,
            "models": [model.id for model in self.models],
            "calls": len(self.calls),
            "failures": len(self.failures),
            "capabilities": self.capability_flags(),
        }

    async def list_models(self) -> list[ModelInfo]:
        return self.capabilities()

    def force_error(self, kind: str) -> None:
        self.fail_queue.append(kind)

    async def chat(self, request: ChatRequest, model: str) -> ChatResponse:
        info = self._model_info(model)
        await self._prepare(request, info)
        usage = self._usage(request, model)
        message = self._message(request, model, info)
        finish_reason = "tool_calls" if "tool_calls" in message else "stop"
        self.calls.append(model)
        self._record_call(model)
        return ChatResponse(
            id=f"chatcmpl-mock-{len(self.calls)}",
            created=int(time.time()),
            model=request.model,
            provider=self.provider_id,
            provider_model=model,
            choices=[ChatChoice(index=0, message=message, finish_reason=finish_reason)],
            usage=usage,
            reason="mock response",
            rate_limit={"provider": self.provider_id, "free": True},
        )

    async def stream(self, request: ChatRequest, model: str) -> AsyncGenerator[ChatChunk, None]:
        info = self._model_info(model)
        await self._prepare(request, info, stream=True)
        usage = self._usage(request, model)
        message = self._message(request, model, info)
        self.calls.append(model)
        self._record_call(model)
        chunk_id = f"chatcmpl-mock-{len(self.calls)}"
        created = int(time.time())
        if "tool_calls" in message:
            call = message["tool_calls"][0]
            yield self._chunk(
                chunk_id,
                created,
                model,
                [
                    {
                        "index": 0,
                        "delta": {
                            "role": "assistant",
                            "tool_calls": [
                                {
                                    "index": 0,
                                    "id": call["id"],
                                    "type": "function",
                                    "function": {"name": call["function"]["name"], "arguments": ""},
                                }
                            ],
                        },
                    }
                ],
            )
            for part in self._split(call["function"]["arguments"], 8):
                yield self._chunk(
                    chunk_id,
                    created,
                    model,
                    [
                        {
                            "index": 0,
                            "delta": {
                                "tool_calls": [{"index": 0, "function": {"arguments": part}}]
                            },
                        }
                    ],
                )
            yield self._chunk(
                chunk_id, created, model, [{"index": 0, "delta": {}, "finish_reason": "tool_calls"}]
            )
        else:
            yield self._chunk(
                chunk_id,
                created,
                model,
                [{"index": 0, "delta": {"role": "assistant", "content": ""}}],
            )
            for part in self._split(str(message.get("content", "")), 12):
                yield self._chunk(
                    chunk_id, created, model, [{"index": 0, "delta": {"content": part}}]
                )
            yield self._chunk(
                chunk_id, created, model, [{"index": 0, "delta": {}, "finish_reason": "stop"}]
            )
        if request.stream_options and request.stream_options.get("include_usage"):
            yield ChatChunk(
                id=chunk_id,
                created=created,
                model=request.model,
                provider=self.provider_id,
                provider_model=model,
                choices=[],
                usage=usage,
            )

    def _chunk(
        self,
        chunk_id: str,
        created: int,
        model: str,
        choices: list[dict[str, Any]],
    ) -> ChatChunk:
        return ChatChunk(
            id=chunk_id,
            created=created,
            model=model,
            provider=self.provider_id,
            provider_model=model,
            choices=choices,
        )

    def _model_info(self, model: str) -> ModelInfo:
        short = model.split("/", 1)[-1] if "/" in model else model
        for info in self.models:
            if info.id == model or info.id.endswith(f"/{short}"):
                return info
        raise ProviderError(
            ErrorKind.INVALID,
            f"unknown mock model: {model}",
            status_code=400,
            provider=self.provider_id,
            model=model,
        )

    async def _prepare(
        self, request: ChatRequest, info: ModelInfo, *, stream: bool = False
    ) -> None:
        ensure_capabilities(
            self.provider_id,
            info.id,
            self.capability_flags(info),
            required_request_capabilities(request, stream=stream),
        )
        if self.fail_queue:
            kind = self.fail_queue.pop(0)
            self.failures.append(kind)
            raise ProviderError(
                kind,
                f"injected {kind} failure",
                status_code=_STATUS.get(ErrorKind(kind), 502),
                provider=self.provider_id,
                model=info.id,
                retry_after=1
                if kind in {ErrorKind.RATE_LIMIT, ErrorKind.QUOTA_EXHAUSTED}
                else None,
            )
        if self.failure_rate and self.random.random() < self.failure_rate:
            self.failures.append(ErrorKind.SERVER)
            raise ProviderError(
                ErrorKind.SERVER,
                "random failure",
                status_code=500,
                provider=self.provider_id,
                model=info.id,
            )
        prompt_chars = sum(len(str(message.content or "")) for message in request.messages)
        if info.context_window and prompt_chars // 4 > info.context_window:
            raise ProviderError(
                ErrorKind.INVALID,
                "prompt exceeds context window",
                status_code=400,
                provider=self.provider_id,
                model=info.id,
            )
        self._check_limits(info.id)
        if self.latency_ms or info.latency_ms:
            await self.sleep(max(self.latency_ms, info.latency_ms) / 1000)

    def _check_limits(self, model: str) -> None:
        limits = self.limits.get(model, {})
        if not limits:
            return
        counts = self._counts(model)
        day_key = datetime.now(UTC).date().isoformat()
        if "rpm" in limits and counts["minute"] >= limits["rpm"]:
            raise ProviderError(
                ErrorKind.RATE_LIMIT,
                "mock rpm limit reached",
                status_code=429,
                provider=self.provider_id,
                model=model,
                retry_after=1,
            )
        if "rpd" in limits and counts["day"] >= limits["rpd"] and counts["day_key"] == day_key:
            raise ProviderError(
                ErrorKind.QUOTA_EXHAUSTED,
                "mock rpd limit reached",
                status_code=429,
                provider=self.provider_id,
                model=model,
                retry_after=60,
            )

    def _counts(self, model: str) -> dict[str, Any]:
        minute = int(time.time() // 60)
        day_key = datetime.now(UTC).date().isoformat()
        state = self._call_index.setdefault(
            (model, day_key),
            {"minute": 0, "day": 0, "minute_index": minute, "day_key": day_key},
        )
        if state["minute_index"] != minute:
            state["minute"] = 0
            state["minute_index"] = minute
        return state

    def _usage(self, request: ChatRequest, model: str) -> Usage:
        prompt = sum(len(str(message.content or "")) // 4 for message in request.messages)
        completion = 24 if model.endswith("strong") else 16
        return Usage(
            prompt_tokens=prompt, completion_tokens=completion, total_tokens=prompt + completion
        )

    def _message(self, request: ChatRequest, model: str, info: ModelInfo) -> dict[str, Any]:
        if request.tools and info.tools:
            tool = request.tools[0]
            name = str(tool.get("function", {}).get("name", "tool"))
            return {
                "role": "assistant",
                "content": None,
                "tool_calls": [
                    {
                        "id": f"call_{len(self.calls) + 1}",
                        "type": "function",
                        "function": {"name": name, "arguments": json.dumps({"ok": True})},
                    }
                ],
            }
        if any(message.role == "tool" for message in request.messages):
            return {"role": "assistant", "content": "Tool result received."}
        verdict = "pass" if info.quality >= 0.6 else "uncertain"
        return {"role": "assistant", "content": f"Mock answer from {model}: {verdict}."}

    def _record_call(self, model: str) -> None:
        counts = self._counts(model)
        counts["minute"] += 1
        counts["day"] += 1

    def _split(self, value: str, size: int) -> list[str]:
        if not value:
            return [""]
        return [value[index : index + size] for index in range(0, len(value), size)]
