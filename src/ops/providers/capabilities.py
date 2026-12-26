from __future__ import annotations

from collections.abc import Iterable, Mapping
from enum import StrEnum

from ops.config import ProviderConfig
from ops.providers.base import ChatRequest, ErrorKind, ModelInfo, ProviderError


class Capability(StrEnum):
    CHAT = "chat"
    STREAM = "stream"
    TOOLS = "tools"
    JSON = "json"
    VISION = "vision"
    EMBEDDINGS = "embeddings"
    LONG_CONTEXT = "long_context"
    REASONING = "reasoning"
    MODEL_DISCOVERY = "model_discovery"
    HEALTH = "health"


def capability_flags(
    *,
    stream: bool = True,
    tools: bool = True,
    structured_output: bool = False,
    vision: bool = False,
    embeddings: bool = False,
    reasoning: bool = False,
    long_context: bool = False,
) -> dict[str, bool]:
    return {
        Capability.CHAT.value: True,
        Capability.STREAM.value: bool(stream),
        Capability.TOOLS.value: bool(tools),
        Capability.JSON.value: bool(structured_output),
        Capability.VISION.value: bool(vision),
        Capability.EMBEDDINGS.value: bool(embeddings),
        Capability.LONG_CONTEXT.value: bool(long_context),
        Capability.REASONING.value: bool(reasoning),
        Capability.MODEL_DISCOVERY.value: True,
        Capability.HEALTH.value: True,
    }


def provider_capabilities(config: ProviderConfig) -> dict[str, bool]:
    return capability_flags(
        stream=config.stream,
        tools=config.tools,
        structured_output=config.structured_output,
        vision=config.vision,
        embeddings=config.embeddings,
        reasoning=config.reasoning,
        long_context=config.context_window is not None,
    )


def model_capabilities(config: ProviderConfig, model: ModelInfo) -> dict[str, bool]:
    flags = provider_capabilities(config)
    flags[Capability.TOOLS.value] = bool(flags[Capability.TOOLS.value] and model.tools)
    flags[Capability.LONG_CONTEXT.value] = bool(
        flags[Capability.LONG_CONTEXT.value] or model.context_window is not None
    )
    return flags


def declared_model_capabilities(config: ProviderConfig | None, model: ModelInfo) -> dict[str, bool]:
    if config is None:
        return capability_flags(
            stream=False,
            tools=model.tools,
            long_context=model.context_window is not None,
        )
    return model_capabilities(config, model)


def required_request_capabilities(
    request: ChatRequest, *, stream: bool = False
) -> tuple[Capability, ...]:
    required: list[Capability] = [Capability.CHAT]
    if stream:
        required.append(Capability.STREAM)
    if request.tools:
        required.append(Capability.TOOLS)
    extra = request.model_extra or {}
    if extra.get("response_format"):
        required.append(Capability.JSON)
    if extra.get("reasoning") or extra.get("reasoning_effort"):
        required.append(Capability.REASONING)
    if _has_image_content(request):
        required.append(Capability.VISION)
    return tuple(required)


def ensure_capabilities(
    provider: str,
    model: str,
    declared: Mapping[str, bool],
    required: Iterable[Capability],
) -> None:
    missing = [capability.value for capability in required if not declared.get(capability.value)]
    if not missing:
        return
    raise ProviderError(
        ErrorKind.UNSUPPORTED,
        f"{provider} does not support {', '.join(missing)} for model {model}",
        status_code=400,
        provider=provider,
        model=model,
    )


def _has_image_content(request: ChatRequest) -> bool:
    for message in request.messages:
        content = message.content
        if not isinstance(content, list):
            continue
        for part in content:
            if isinstance(part, dict) and part.get("type") in {"image_url", "input_image"}:
                return True
    return False
