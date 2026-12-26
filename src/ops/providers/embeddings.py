"""Provider-backed embedding adapters with batching, retries, and redaction."""

from __future__ import annotations

import asyncio
import math
import re
import time
from collections.abc import Awaitable, Callable, Sequence
from typing import Any, Protocol

import httpx
from pydantic import BaseModel, ConfigDict, Field, field_validator

from ops.config import ProviderConfig
from ops.index.embed import EMBEDDING_DIMENSIONS, EMBEDDING_MODEL, hash_embedding
from ops.providers.base import ErrorKind, ProviderError
from ops.secrets.store import SecretStore

_BEARER_PATTERN = re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._~+/=-]+")
_TOKEN_PATTERN = re.compile(r"\b(?:sk|oc_sk)-[A-Za-z0-9._-]{6,}\b")


class EmbeddingRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    texts: list[str] = Field(min_length=1, max_length=4096)
    model: str | None = None
    dimensions: int | None = Field(default=None, ge=1, le=16384)

    @field_validator("texts")
    @classmethod
    def texts_not_blank(cls, value: list[str]) -> list[str]:
        for text in value:
            if not isinstance(text, str) or not text.strip():
                raise ValueError("embedding texts must be non-empty strings")
            if len(text) > 100_000:
                raise ValueError("embedding text exceeds 100000 characters")
        return value


class EmbeddingUsage(BaseModel):
    prompt_tokens: int = 0
    total_tokens: int = 0


class EmbeddingResponse(BaseModel):
    provider: str
    model: str
    vectors: list[list[float]]
    dimensions: int
    usage: EmbeddingUsage = Field(default_factory=EmbeddingUsage)
    attempts: int = 1
    retries: int = 0
    latency_ms: float = 0.0


class EmbeddingProvider(Protocol):
    @property
    def provider_id(self) -> str: ...

    def supports_embeddings(self) -> bool: ...

    async def embed(self, request: EmbeddingRequest) -> EmbeddingResponse: ...

    async def aclose(self) -> None: ...


class MockEmbeddingProvider:
    """Deterministic local hash embeddings for tests and offline use."""

    def __init__(
        self,
        provider_id: str = "mock",
        *,
        model: str = EMBEDDING_MODEL,
        dimensions: int = EMBEDDING_DIMENSIONS,
    ) -> None:
        if dimensions != EMBEDDING_DIMENSIONS:
            raise ValueError(f"mock embeddings only support {EMBEDDING_DIMENSIONS} dimensions")
        self._provider_id = provider_id
        self.model = model
        self.dimensions = dimensions

    @property
    def provider_id(self) -> str:
        return self._provider_id

    def supports_embeddings(self) -> bool:
        return True

    async def embed(self, request: EmbeddingRequest) -> EmbeddingResponse:
        expected = request.dimensions or self.dimensions
        if expected != self.dimensions:
            raise ProviderError(
                ErrorKind.INVALID,
                f"embedding dimension mismatch: expected {expected}, got {self.dimensions}",
                status_code=422,
                provider=self.provider_id,
                model=request.model or self.model,
            )
        vectors = [list(hash_embedding(text)) for text in request.texts]
        tokens = sum(max(1, len(text) // 4) for text in request.texts)
        return EmbeddingResponse(
            provider=self.provider_id,
            model=request.model or self.model,
            vectors=vectors,
            dimensions=self.dimensions,
            usage=EmbeddingUsage(prompt_tokens=tokens, total_tokens=tokens),
        )

    async def aclose(self) -> None:
        return None


class OpenAICompatibleEmbeddings:
    """OpenAI-compatible /embeddings adapter with bounded retries and validation."""

    def __init__(
        self,
        provider_id: str,
        config: ProviderConfig,
        secrets: SecretStore,
        *,
        client: httpx.AsyncClient | None = None,
        sleeper: Callable[[float], Awaitable[None]] | None = None,
        backoff_base_seconds: float = 0.25,
        max_backoff_seconds: float = 8.0,
    ) -> None:
        self._provider_id = provider_id
        self.config = config
        self.secrets = secrets
        self.client = client or httpx.AsyncClient(
            timeout=httpx.Timeout(config.embedding_timeout_seconds, connect=5.0),
            headers={"User-Agent": "ops-adaptive-model-optimizer/0.1"},
        )
        self._owns_client = client is None
        self.sleeper: Callable[[float], Awaitable[None]] = sleeper or asyncio.sleep
        self.backoff_base_seconds = max(0.0, backoff_base_seconds)
        self.max_backoff_seconds = max(0.0, max_backoff_seconds)

    @property
    def provider_id(self) -> str:
        return self._provider_id

    def supports_embeddings(self) -> bool:
        return bool(self.config.embeddings)

    async def aclose(self) -> None:
        if self._owns_client:
            await self.client.aclose()

    async def embed(self, request: EmbeddingRequest) -> EmbeddingResponse:
        if not self.config.embeddings:
            raise ProviderError(
                ErrorKind.UNSUPPORTED,
                f"{self.provider_id} does not declare embeddings support",
                status_code=400,
                provider=self.provider_id,
                model=request.model or self.config.embedding_model or "unknown",
            )
        model = self._resolve_model(request.model)
        expected = request.dimensions or self.config.embedding_dimensions
        vectors: list[list[float]] = []
        usage = EmbeddingUsage()
        attempts = 0
        retries = 0
        started = time.perf_counter()
        batch_size = max(1, self.config.embedding_batch_size)
        for start in range(0, len(request.texts), batch_size):
            batch = request.texts[start : start + batch_size]
            response, batch_usage, batch_attempts, batch_retries = await self._embed_batch(
                batch, model, request.dimensions
            )
            attempts += batch_attempts
            retries += batch_retries
            usage = EmbeddingUsage(
                prompt_tokens=usage.prompt_tokens + batch_usage.prompt_tokens,
                total_tokens=usage.total_tokens + batch_usage.total_tokens,
            )
            if len(response) != len(batch):
                raise ProviderError(
                    ErrorKind.SERVER,
                    f"embeddings: expected {len(batch)} vectors, received {len(response)}",
                    status_code=502,
                    provider=self.provider_id,
                    model=model,
                )
            for vector in response:
                dimensions = len(vector)
                if dimensions == 0 or not all(math.isfinite(value) for value in vector):
                    raise ProviderError(
                        ErrorKind.INVALID,
                        "embeddings: provider returned an invalid vector",
                        status_code=502,
                        provider=self.provider_id,
                        model=model,
                    )
                if expected is not None and dimensions != expected:
                    raise ProviderError(
                        ErrorKind.INVALID,
                        f"embedding dimension mismatch: expected {expected}, got {dimensions}",
                        status_code=502,
                        provider=self.provider_id,
                        model=model,
                    )
                if vectors and dimensions != len(vectors[0]):
                    raise ProviderError(
                        ErrorKind.INVALID,
                        "embeddings: inconsistent vector dimensions across batches",
                        status_code=502,
                        provider=self.provider_id,
                        model=model,
                    )
                vectors.append(vector)
        return EmbeddingResponse(
            provider=self.provider_id,
            model=model,
            vectors=vectors,
            dimensions=len(vectors[0]) if vectors else (expected or 0),
            usage=usage,
            attempts=attempts,
            retries=retries,
            latency_ms=round((time.perf_counter() - started) * 1000.0, 3),
        )

    def _resolve_model(self, requested: str | None) -> str:
        model = (requested or self.config.embedding_model or "").strip()
        if not model:
            raise ProviderError(
                ErrorKind.INVALID,
                f"{self.provider_id} requires embedding_model or a per-request model",
                status_code=422,
                provider=self.provider_id,
            )
        return model

    def _requires_key(self) -> bool:
        base = (self.config.base_url or "").lower()
        local = base.startswith("http://127.0.0.1") or base.startswith("http://localhost")
        return bool(self.config.api_key_env) and not local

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

    def _url(self) -> str:
        return (
            (self.config.base_url or "").rstrip("/") + "/" + self.config.embedding_path.lstrip("/")
        )

    async def _embed_batch(
        self, texts: Sequence[str], model: str, dimensions: int | None
    ) -> tuple[list[list[float]], EmbeddingUsage, int, int]:
        payload: dict[str, Any] = {"model": model, "input": list(texts)}
        if dimensions is not None:
            payload["dimensions"] = dimensions
        attempts = 0
        retries = 0
        max_attempts = self.config.embedding_max_retries + 1
        while True:
            attempts += 1
            try:
                response = await self.client.post(
                    self._url(),
                    headers=self._headers(),
                    json=payload,
                    timeout=self.config.embedding_timeout_seconds,
                )
                if response.is_error:
                    raise self._error_from_response(response, model)
                data = self._json_object(response)
                vectors, usage = self._parse_response(data, model)
                return vectors, usage, attempts, retries
            except httpx.TimeoutException as exc:
                error = ProviderError(
                    ErrorKind.TIMEOUT,
                    "embeddings request timed out",
                    status_code=504,
                    provider=self.provider_id,
                    model=model,
                )
                retryable = True
                cause: Exception = exc
            except httpx.RequestError as exc:
                error = ProviderError(
                    ErrorKind.SERVER,
                    "embeddings request failed",
                    status_code=502,
                    provider=self.provider_id,
                    model=model,
                )
                retryable = True
                cause = exc
            except ProviderError as exc:
                error = exc
                retryable = exc.kind in {
                    ErrorKind.TIMEOUT.value,
                    ErrorKind.SERVER.value,
                    ErrorKind.RATE_LIMIT.value,
                }
                cause = exc
            if not retryable or attempts >= max_attempts:
                raise error from cause
            retries += 1
            delay = self._retry_delay(error, retries)
            if delay > 0:
                await self.sleeper(delay)

    def _retry_delay(self, error: ProviderError, retry_number: int) -> float:
        if error.retry_after is not None:
            return max(0.0, min(float(error.retry_after), self.max_backoff_seconds))
        exponent = max(0, retry_number - 1)
        return min(self.backoff_base_seconds * (2.0**exponent), self.max_backoff_seconds)

    def _json_object(self, response: httpx.Response) -> dict[str, Any]:
        try:
            payload: Any = response.json()
        except ValueError as exc:
            raise ProviderError(
                ErrorKind.SERVER,
                "embeddings: invalid JSON response",
                status_code=502,
                provider=self.provider_id,
            ) from exc
        if not isinstance(payload, dict):
            raise ProviderError(
                ErrorKind.SERVER,
                "embeddings: unexpected response shape",
                status_code=502,
                provider=self.provider_id,
            )
        return payload

    def _parse_response(
        self, data: dict[str, Any], model: str
    ) -> tuple[list[list[float]], EmbeddingUsage]:
        raw_items = data.get("data")
        if not isinstance(raw_items, list):
            raise ProviderError(
                ErrorKind.SERVER,
                "embeddings: response is missing data",
                status_code=502,
                provider=self.provider_id,
                model=model,
            )
        indexed: list[tuple[int, list[float]]] = []
        for position, item in enumerate(raw_items):
            if not isinstance(item, dict):
                raise ProviderError(
                    ErrorKind.SERVER,
                    "embeddings: response item is not an object",
                    status_code=502,
                    provider=self.provider_id,
                    model=model,
                )
            raw_vector = item.get("embedding")
            if not isinstance(raw_vector, list):
                raise ProviderError(
                    ErrorKind.SERVER,
                    "embeddings: response item is missing an embedding",
                    status_code=502,
                    provider=self.provider_id,
                    model=model,
                )
            vector: list[float] = []
            for value in raw_vector:
                if isinstance(value, bool) or not isinstance(value, (int, float)):
                    raise ProviderError(
                        ErrorKind.SERVER,
                        "embeddings: vector contains non-numeric values",
                        status_code=502,
                        provider=self.provider_id,
                        model=model,
                    )
                vector.append(float(value))
            index = item.get("index")
            order = (
                int(index) if isinstance(index, int) and not isinstance(index, bool) else position
            )
            indexed.append((order, vector))
        indexed.sort(key=lambda entry: entry[0])
        parsed_usage = data.get("usage")
        usage = EmbeddingUsage()
        if isinstance(parsed_usage, dict):
            prompt = self._as_int(parsed_usage.get("prompt_tokens"))
            total = self._as_int(parsed_usage.get("total_tokens"))
            usage = EmbeddingUsage(prompt_tokens=prompt, total_tokens=total or prompt)
        return [vector for _, vector in indexed], usage

    def _as_int(self, value: Any) -> int:
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            return 0
        return max(0, int(value))

    def _error_from_response(self, response: httpx.Response, model: str) -> ProviderError:
        try:
            payload: Any = response.json()
        except ValueError:
            payload = {}
        message = self._message(payload, response.status_code)
        kind = self._classify(response.status_code, payload)
        retry_after: float | None = None
        header = response.headers.get("Retry-After")
        if header:
            try:
                retry_after = max(0.0, float(header))
            except ValueError:
                retry_after = None
        return ProviderError(
            kind,
            f"embeddings: {message}",
            status_code=response.status_code,
            provider=self.provider_id,
            model=model,
            retry_after=retry_after,
        )

    def _message(self, payload: Any, status: int) -> str:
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
