from __future__ import annotations

import json
import re
import time
from collections.abc import AsyncGenerator
from typing import Any
from urllib.parse import urlsplit, urlunsplit

import httpx

from ops.config import ProviderConfig
from ops.providers.base import (
    ChatChunk,
    ChatRequest,
    ChatResponse,
    ErrorKind,
    ModelInfo,
    ProviderError,
    Usage,
)
from ops.providers.capabilities import (
    ensure_capabilities,
    model_capabilities,
    provider_capabilities,
    required_request_capabilities,
)
from ops.providers.urls import validate_base_url
from ops.quota.headers import RateLimitHeaders
from ops.secrets.store import SecretStore

_BEARER_PATTERN = re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._~+/=-]+")
_TOKEN_PATTERN = re.compile(r"\b(?:sk|oc_sk)-[A-Za-z0-9._-]{6,}\b")


class OpenAICompatibleProvider:
    def __init__(
        self,
        provider_id: str,
        config: ProviderConfig,
        secrets: SecretStore,
        *,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        validate_base_url(config.base_url)
        self._provider_id = provider_id
        self.config = config
        self.secrets = secrets
        self.client = client or httpx.AsyncClient(
            timeout=httpx.Timeout(30.0, connect=5.0, read=30.0, write=10.0, pool=5.0),
            limits=httpx.Limits(max_keepalive_connections=20, max_connections=100),
            headers={"User-Agent": "ops-adaptive-model-optimizer/0.1"},
        )
        self._owns_client = client is None
        self._models: list[ModelInfo] = []

    @property
    def provider_id(self) -> str:
        return self._provider_id

    async def aclose(self) -> None:
        if self._owns_client:
            await self.client.aclose()

    def capabilities(self) -> list[ModelInfo]:
        if self._models:
            return list(self._models)
        return [
            ModelInfo(
                id=f"{self.provider_id}/{model}",
                provider=self.provider_id,
                tools=self.config.tools,
                free=self.config.free,
                feedback_possible=self.config.feedback_possible,
                context_window=self.config.context_window,
                quality=self.config.quality,
                latency_ms=self.config.latency_ms,
                source_url=self.config.source_url,
            )
            for model in self.config.models
        ]

    def capability_flags(self, model: ModelInfo | None = None) -> dict[str, bool]:
        if model is None:
            return provider_capabilities(self.config)
        return model_capabilities(self.config, model)

    def health(self) -> dict[str, Any]:
        return {
            "provider": self.provider_id,
            "status": "configured",
            "live": False,
            "base_url": self.config.base_url,
            "model_count": len(self.capabilities()),
            "free": self.config.free,
            "feedback_possible": self.config.feedback_possible,
            "capabilities": self.capability_flags(),
        }

    async def list_models(self) -> list[ModelInfo]:
        url = self._models_url()
        try:
            response = await self.client.get(
                url, headers=self._headers(), timeout=self.config.timeout_seconds
            )
        except httpx.TimeoutException as exc:
            raise self._error(ErrorKind.TIMEOUT, "model list timed out", response=None) from exc
        except httpx.RequestError as exc:
            raise self._error(ErrorKind.SERVER, "model list request failed", response=None) from exc
        if response.is_error:
            raise self._error_from_response(response, "model list")
        payload = self._json_object(response, "model list")
        raw_models = payload.get("data") or payload.get("models") or []
        if not isinstance(raw_models, list):
            raw_models = []
        models = [self._model_from_raw(item) for item in raw_models if isinstance(item, dict)]
        configured = set(self.config.models)
        if configured:
            models = [model for model in models if model.id.split("/", 1)[-1] in configured]
            missing = configured - {model.id.split("/", 1)[-1] for model in models}
            models.extend(self._configured_model(name) for name in sorted(missing))
        if not models:
            models = self.capabilities()
        self._models = models
        return list(models)

    async def chat(self, request: ChatRequest, model: str) -> ChatResponse:
        ensure_capabilities(
            self.provider_id,
            model,
            self._declared_for_model(model),
            required_request_capabilities(request),
        )
        payload = request.to_payload()
        payload["model"] = self._short_model(model)
        payload.pop("stream", None)
        payload.pop("stream_options", None)
        try:
            response = await self.client.post(
                self._chat_url(),
                headers=self._headers(),
                json=payload,
                timeout=self.config.timeout_seconds,
            )
        except httpx.TimeoutException as exc:
            raise self._error(
                ErrorKind.TIMEOUT, "chat request timed out", response=None, model=model
            ) from exc
        except httpx.RequestError as exc:
            raise self._error(
                ErrorKind.SERVER, "chat request failed", response=None, model=model
            ) from exc
        if response.is_error:
            raise self._error_from_response(response, "chat", model=model)
        data = self._json_object(response, "chat", model=model)
        rate_limit = RateLimitHeaders.from_mapping(dict(response.headers)).as_dict()
        choices = data.get("choices") or []
        return ChatResponse(
            id=str(data.get("id", f"chatcmpl-ops-{int(time.time())}")),
            created=int(data.get("created") or time.time()),
            model=request.model,
            provider=self.provider_id,
            provider_model=model,
            choices=choices,
            usage=Usage.model_validate(data.get("usage") or {}),
            reason=f"{self.provider_id} response",
            rate_limit=rate_limit,
        )

    async def stream(self, request: ChatRequest, model: str) -> AsyncGenerator[ChatChunk, None]:
        ensure_capabilities(
            self.provider_id,
            model,
            self._declared_for_model(model),
            required_request_capabilities(request, stream=True),
        )
        payload = request.to_payload()
        payload["model"] = self._short_model(model)
        payload["stream"] = True
        try:
            async with self.client.stream(
                "POST",
                self._chat_url(),
                headers=self._headers(),
                json=payload,
            ) as response:
                if response.is_error:
                    body = await response.aread()
                    error_response = httpx.Response(
                        response.status_code,
                        headers=response.headers,
                        content=body,
                    )
                    raise self._error_from_response(error_response, "stream", model=model)
                async for line in response.aiter_lines():
                    if not line.startswith("data:"):
                        continue
                    data = line[5:].strip()
                    if not data or data == "[DONE]":
                        break
                    yield self._chunk_from_json(data, request.model, model)
        except httpx.TimeoutException as exc:
            raise self._error(
                ErrorKind.TIMEOUT, "stream timed out", response=None, model=model
            ) from exc
        except httpx.RequestError as exc:
            raise self._error(
                ErrorKind.SERVER, "stream request failed", response=None, model=model
            ) from exc

    def _chunk_from_json(self, raw: str, alias: str, model: str) -> ChatChunk:
        try:
            parsed: Any = json.loads(raw)
        except json.JSONDecodeError:
            parsed = None
        if not isinstance(parsed, dict):
            parsed = {"choices": [{"index": 0, "delta": {"content": raw}, "finish_reason": None}]}
        payload: dict[str, Any] = parsed
        if not isinstance(payload, dict):
            payload = {}
        choice = payload.get("choices") or [{}]
        error_kind: str | None = None
        finish = choice[0].get("finish_reason") if isinstance(choice[0], dict) else None
        if finish == "error" or payload.get("error"):
            error_kind = ErrorKind.SERVER.value
        return ChatChunk(
            id=str(payload.get("id", f"chatcmpl-ops-{int(time.time())}")),
            created=int(payload.get("created") or time.time()),
            model=alias,
            provider=self.provider_id,
            provider_model=model,
            choices=choice,
            usage=payload.get("usage"),
            error_kind=error_kind,
        )

    def _headers(self) -> dict[str, str]:
        headers = {"Content-Type": "application/json"}
        key = self.secrets.get(self.provider_id, self.config.api_key_env)
        if key:
            if self.config.auth_header.lower() == "authorization":
                scheme = self.config.auth_scheme or ""
                headers[self.config.auth_header] = f"{scheme} {key}".strip()
            else:
                headers[self.config.auth_header] = key
        elif self._requires_key():
            raise ProviderError(
                ErrorKind.AUTH,
                f"missing API key for {self.provider_id}",
                status_code=401,
                provider=self.provider_id,
            )
        return headers

    def _requires_key(self) -> bool:
        base = (self.config.base_url or "").lower()
        local = base.startswith("http://127.0.0.1") or base.startswith("http://localhost")
        return bool(self.config.api_key_env) and not local

    def _chat_url(self) -> str:
        return self._join(self.config.base_url or "", self.config.chat_path)

    def _models_url(self) -> str:
        base = self.config.base_url or ""
        if self.config.models_kind == "native_models":
            parts = urlsplit(base)
            return urlunsplit((parts.scheme, parts.netloc, self.config.models_path, "", ""))
        return self._join(base, self.config.models_path)

    def _join(self, base: str, path: str) -> str:
        return base.rstrip("/") + "/" + path.lstrip("/")

    def _short_model(self, model: str) -> str:
        return model.split("/", 1)[-1] if "/" in model else model

    def _declared_for_model(self, model: str) -> dict[str, bool]:
        short = self._short_model(model)
        for info in self._models:
            if info.id == model or info.id.split("/", 1)[-1] == short:
                return self.capability_flags(info)
        return self.capability_flags()

    def _model_from_raw(self, raw: dict[str, Any]) -> ModelInfo:
        model_id = str(raw.get("id") or raw.get("name") or "unknown")
        capabilities = raw.get("capabilities") or {}
        tools = capabilities.get("tools") if isinstance(capabilities, dict) else None
        tool_supported = (
            bool(tools.get("supported")) if isinstance(tools, dict) else self.config.tools
        )
        limit = raw.get("limit") or {}
        context = limit.get("context") if isinstance(limit, dict) else None
        pricing = raw.get("pricing") or {}
        price_in = pricing.get("prompt") if isinstance(pricing, dict) else None
        price_out = pricing.get("completion") if isinstance(pricing, dict) else None
        return ModelInfo(
            id=f"{self.provider_id}/{model_id}",
            provider=self.provider_id,
            context_window=self._as_int(context),
            tools=tool_supported,
            free=self.config.free or str(raw.get("free", "")).lower() == "true",
            feedback_possible=self.config.feedback_possible,
            price_in=self._as_float(price_in),
            price_out=self._as_float(price_out),
            quality=self.config.quality,
            latency_ms=self.config.latency_ms,
            fetched_at=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            source_url=self.config.source_url or self.config.base_url,
            raw=raw,
        )

    def _configured_model(self, name: str) -> ModelInfo:
        return ModelInfo(
            id=f"{self.provider_id}/{name}",
            provider=self.provider_id,
            tools=self.config.tools,
            free=self.config.free,
            feedback_possible=self.config.feedback_possible,
            context_window=self.config.context_window,
            quality=self.config.quality,
            latency_ms=self.config.latency_ms,
            fetched_at=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            source_url=self.config.source_url or self.config.base_url,
        )

    def _as_int(self, value: Any) -> int | None:
        try:
            return int(value) if value is not None else None
        except (TypeError, ValueError):
            return None

    def _as_float(self, value: Any) -> float | None:
        try:
            return float(value) if value is not None else None
        except (TypeError, ValueError):
            return None

    def _json_object(
        self, response: httpx.Response, action: str, model: str = "unknown"
    ) -> dict[str, Any]:
        try:
            payload: Any = response.json()
        except ValueError as exc:
            raise ProviderError(
                ErrorKind.SERVER,
                f"{action}: invalid JSON response",
                status_code=502,
                provider=self.provider_id,
                model=model,
            ) from exc
        if not isinstance(payload, dict):
            raise ProviderError(
                ErrorKind.SERVER,
                f"{action}: unexpected response shape",
                status_code=502,
                provider=self.provider_id,
                model=model,
            )
        return payload

    def _error_from_response(
        self, response: httpx.Response, action: str, model: str = "unknown"
    ) -> ProviderError:
        try:
            payload: Any = response.json()
        except ValueError:
            payload = {}
        message = self._message_from_payload(payload, response.status_code)
        kind = self._classify(response.status_code, payload)
        limits = RateLimitHeaders.from_mapping(dict(response.headers))
        return ProviderError(
            kind,
            f"{action}: {message}",
            status_code=response.status_code,
            provider=self.provider_id,
            model=model,
            retry_after=limits.retry_after_seconds,
            headers=limits.as_dict(),
        )

    def _error(
        self,
        kind: str,
        message: str,
        *,
        response: httpx.Response | None,
        model: str = "unknown",
    ) -> ProviderError:
        limits = (
            RateLimitHeaders.from_mapping(dict(response.headers))
            if response
            else RateLimitHeaders()
        )
        return ProviderError(
            kind,
            message,
            status_code=response.status_code if response else 504,
            provider=self.provider_id,
            model=model,
            retry_after=limits.retry_after_seconds,
            headers=limits.as_dict(),
        )

    def _message_from_payload(self, payload: Any, status: int) -> str:
        message = ""
        if isinstance(payload, dict):
            error = payload.get("error")
            if isinstance(error, dict) and error.get("message"):
                message = str(error["message"])
            elif isinstance(error, str):
                message = error
        if not message:
            message = f"upstream returned {status}"
        return self._redact(message.replace("\n", " "))[:300]

    def _redact(self, text: str) -> str:
        key: str | None = None
        try:
            key = self.secrets.get(self.provider_id, self.config.api_key_env)
        except Exception:
            key = None
        if key:
            text = text.replace(key, "[redacted]")
        text = _BEARER_PATTERN.sub("Bearer [redacted]", text)
        return _TOKEN_PATTERN.sub("[redacted]", text)

    def _classify(self, status: int, payload: Any) -> str:
        if status in {401, 403}:
            return ErrorKind.AUTH.value
        if status == 408:
            return ErrorKind.TIMEOUT.value
        if status == 429:
            text = str(payload).lower()
            if any(word in text for word in ("quota", "credit", "billing", "insufficient")):
                return ErrorKind.QUOTA_EXHAUSTED.value
            return ErrorKind.RATE_LIMIT.value
        if status >= 500:
            return ErrorKind.SERVER.value
        if 400 <= status < 500:
            return ErrorKind.INVALID.value
        return ErrorKind.UNKNOWN.value
