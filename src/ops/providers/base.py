from __future__ import annotations

from collections.abc import AsyncGenerator, Mapping
from enum import StrEnum
from typing import Any, Protocol

from pydantic import BaseModel, ConfigDict, Field


class ErrorKind(StrEnum):
    RATE_LIMIT = "rate_limit"
    QUOTA_EXHAUSTED = "quota_exhausted"
    SERVER = "server"
    TIMEOUT = "timeout"
    AUTH = "auth"
    INVALID = "invalid"
    UNSUPPORTED = "unsupported_capability"
    UNKNOWN = "unknown"


class ProviderError(Exception):
    def __init__(
        self,
        kind: str,
        message: str,
        *,
        status_code: int = 502,
        provider: str = "unknown",
        model: str = "unknown",
        retry_after: float | None = None,
        headers: Mapping[str, str | int | float] | None = None,
    ) -> None:
        super().__init__(message)
        self.kind = kind
        self.message = message
        self.status_code = status_code
        self.provider = provider
        self.model = model
        self.retry_after = retry_after
        self.headers = headers or {}
        self.attempts = 1
        self.retries = 0

    def public_message(self) -> str:
        return f"{self.provider} failed: {self.message}"


class ChatMessage(BaseModel):
    model_config = ConfigDict(extra="allow")

    role: str
    content: Any = None
    name: str | None = None
    tool_call_id: str | None = None
    tool_calls: list[dict[str, Any]] | None = None


class ChatRequest(BaseModel):
    model_config = ConfigDict(extra="allow")

    model: str
    messages: list[ChatMessage] = Field(min_length=1)
    tools: list[dict[str, Any]] | None = None
    tool_choice: Any = None
    stream: bool = False
    stream_options: dict[str, Any] | None = None
    temperature: float | None = None
    top_p: float | None = None
    max_tokens: int | None = None
    parallel_tool_calls: bool | None = None
    ops: dict[str, Any] | None = None
    deadline: str | None = None
    request_id: str | None = None

    def to_payload(self) -> dict[str, Any]:
        return self.model_dump(
            mode="json",
            exclude_none=True,
            exclude={"ops", "deadline", "request_id"},
        )


class Usage(BaseModel):
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0


class ChatChoice(BaseModel):
    index: int = 0
    message: dict[str, Any] = Field(default_factory=dict)
    finish_reason: str | None = "stop"


class ChatResponse(BaseModel):
    id: str
    created: int
    model: str
    provider: str
    provider_model: str
    choices: list[ChatChoice]
    usage: Usage = Field(default_factory=Usage)
    reason: str = "selected"
    switches: list[str] = Field(default_factory=list)
    rate_limit: dict[str, Any] | None = None
    attempts: int = 1
    retries: int = 0


class ChatChunk(BaseModel):
    id: str
    created: int
    model: str
    provider: str
    provider_model: str
    choices: list[dict[str, Any]] = Field(default_factory=list)
    usage: Usage | None = None
    error_kind: str | None = None


class ModelInfo(BaseModel):
    id: str
    provider: str
    object: str = "model"
    owned_by: str = "ops"
    context_window: int | None = None
    tools: bool = False
    free: bool = False
    feedback_possible: bool = False
    price_in: float | None = None
    price_out: float | None = None
    quality: float = 0.5
    latency_ms: float = 500.0
    fetched_at: str | None = None
    source_url: str | None = None
    raw: dict[str, Any] = Field(default_factory=dict)


class Provider(Protocol):
    @property
    def provider_id(self) -> str: ...

    async def chat(self, request: ChatRequest, model: str) -> ChatResponse: ...

    def stream(self, request: ChatRequest, model: str) -> AsyncGenerator[ChatChunk, None]: ...

    async def list_models(self) -> list[ModelInfo]: ...

    def capabilities(self) -> list[ModelInfo]: ...

    def capability_flags(self, model: ModelInfo | None = None) -> dict[str, bool]: ...

    def health(self) -> dict[str, Any]: ...
