from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi import FastAPI
from httpx import AsyncClient

from ops.config import AppConfig, ProviderConfig
from ops.gateway.state import GatewayState
from ops.index.embed import EMBEDDING_DIMENSIONS, hash_embedding
from ops.providers.base import ErrorKind, ProviderError
from ops.providers.embeddings import (
    EmbeddingRequest,
    MockEmbeddingProvider,
    OpenAICompatibleEmbeddings,
)
from ops.providers.registry import ProviderRegistry
from ops.secrets.store import SecretStore

PASSWORD = "correct horse battery staple"
EMAIL = "admin@example.com"
API_KEY = "sk-secret-abcdef123456"


def _embedding_config(**overrides: Any) -> ProviderConfig:
    values: dict[str, Any] = {
        "enabled": True,
        "kind": "openai",
        "base_url": "https://api.example.test/v1",
        "api_key_env": "TEST_EMBED_KEY",
        "models": [],
        "free": False,
        "source_url": "https://api.example.test/docs",
        "embeddings": True,
        "embedding_model": "text-embedding-3-small",
        "embedding_dimensions": 3,
        "embedding_batch_size": 2,
        "embedding_max_retries": 2,
        "embedding_timeout_seconds": 5.0,
    }
    values.update(overrides)
    return ProviderConfig(**values)


async def _signup(client: AsyncClient) -> tuple[str, str]:
    response = await client.post("/v1/ops/auth/signup", json={"email": EMAIL, "password": PASSWORD})
    assert response.status_code == 200, response.text
    body = response.json()
    return str(body["csrf"]), str(body["user"]["id"])


async def test_openai_compatible_embeddings_batches_orders_retries_and_redacts(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("TEST_EMBED_KEY", API_KEY)
    requests: list[dict[str, Any]] = []
    seen_headers: list[str] = []
    sleeps: list[float] = []

    def handler(request: httpx.Request) -> httpx.Response:
        payload = json.loads(request.content)
        requests.append(payload)
        seen_headers.append(request.headers.get("authorization", ""))
        assert request.url.path == "/v1/embeddings"
        assert request.url.host == "api.example.test"
        if len(requests) == 1:
            return httpx.Response(
                429,
                headers={"Retry-After": "0.5"},
                json={"error": {"message": f"rate limited for {API_KEY}"}},
            )
        texts = payload["input"]
        data = [
            {"index": position, "embedding": [float(len(text)), 1.0, 2.0]}
            for position, text in enumerate(texts)
        ]
        return httpx.Response(
            200,
            json={
                "data": list(reversed(data)),
                "usage": {
                    "prompt_tokens": 2 * len(texts),
                    "total_tokens": 2 * len(texts),
                },
            },
        )

    async def sleeper(delay: float) -> None:
        sleeps.append(delay)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http_client:
        adapter = OpenAICompatibleEmbeddings(
            "paid",
            _embedding_config(),
            SecretStore(tmp_path / "secrets"),
            client=http_client,
            sleeper=sleeper,
        )
        response = await adapter.embed(EmbeddingRequest(texts=["alpha", "beta", "gamma"]))

    assert [request["input"] for request in requests] == [
        ["alpha", "beta"],
        ["alpha", "beta"],
        ["gamma"],
    ]
    assert {request["model"] for request in requests} == {"text-embedding-3-small"}
    assert seen_headers == [f"Bearer {API_KEY}"] * 3
    assert sleeps == [0.5]
    assert response.provider == "paid"
    assert response.model == "text-embedding-3-small"
    assert response.dimensions == 3
    assert response.vectors == [[5.0, 1.0, 2.0], [4.0, 1.0, 2.0], [5.0, 1.0, 2.0]]
    assert response.usage.total_tokens == 6
    assert response.attempts == 3
    assert response.retries == 1
    assert API_KEY not in str(response.model_dump())


async def test_openai_compatible_embeddings_validation_and_error_classification(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("TEST_EMBED_KEY", API_KEY)
    secrets = SecretStore(tmp_path / "secrets")

    def dimension_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={"data": [{"index": 0, "embedding": [0.1, 0.2]}], "usage": {}},
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(dimension_handler)) as http_client:
        adapter = OpenAICompatibleEmbeddings(
            "paid", _embedding_config(), secrets, client=http_client
        )
        with pytest.raises(ProviderError) as mismatch:
            await adapter.embed(EmbeddingRequest(texts=["alpha"]))
    assert mismatch.value.kind == ErrorKind.INVALID.value
    assert mismatch.value.status_code == 502
    assert "dimension mismatch" in mismatch.value.message

    calls: list[httpx.Request] = []

    def rejecting_handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return httpx.Response(
            400,
            json={
                "error": {
                    "message": f"bad key {API_KEY} with Bearer abc.def.ghi and sk-othersecret123"
                }
            },
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(rejecting_handler)) as http_client:
        adapter = OpenAICompatibleEmbeddings(
            "paid", _embedding_config(), secrets, client=http_client
        )
        with pytest.raises(ProviderError) as rejected:
            await adapter.embed(EmbeddingRequest(texts=["alpha"]))
    message = rejected.value.public_message()
    assert rejected.value.kind == ErrorKind.INVALID.value
    assert rejected.value.status_code == 400
    assert len(calls) == 1
    for secret in (API_KEY, "abc.def.ghi", "sk-othersecret123"):
        assert secret not in message
    assert "[redacted]" in message

    monkeypatch.delenv("TEST_EMBED_KEY", raising=False)
    attempts: list[httpx.Request] = []

    def forbidden_handler(request: httpx.Request) -> httpx.Response:
        attempts.append(request)
        return httpx.Response(200, json={"data": [], "usage": {}})

    async with httpx.AsyncClient(transport=httpx.MockTransport(forbidden_handler)) as http_client:
        adapter = OpenAICompatibleEmbeddings(
            "paid", _embedding_config(), secrets, client=http_client
        )
        with pytest.raises(ProviderError) as missing:
            await adapter.embed(EmbeddingRequest(texts=["alpha"]))
    assert missing.value.kind == ErrorKind.AUTH.value
    assert missing.value.status_code == 401
    assert attempts == []

    async with httpx.AsyncClient(transport=httpx.MockTransport(dimension_handler)) as http_client:
        adapter = OpenAICompatibleEmbeddings(
            "paid", _embedding_config(embeddings=False), secrets, client=http_client
        )
        with pytest.raises(ProviderError) as unsupported:
            await adapter.embed(EmbeddingRequest(texts=["alpha"]))
    assert unsupported.value.kind == ErrorKind.UNSUPPORTED.value
    assert unsupported.value.status_code == 400

    async with httpx.AsyncClient(transport=httpx.MockTransport(dimension_handler)) as http_client:
        adapter = OpenAICompatibleEmbeddings(
            "paid", _embedding_config(embedding_model=None), secrets, client=http_client
        )
        with pytest.raises(ProviderError) as no_model:
            await adapter.embed(EmbeddingRequest(texts=["alpha"]))
    assert no_model.value.kind == ErrorKind.INVALID.value
    assert no_model.value.status_code == 422


async def test_openai_compatible_embeddings_timeout_and_server_retry(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("TEST_EMBED_KEY", API_KEY)
    secrets = SecretStore(tmp_path / "secrets")
    sleeps: list[float] = []
    attempts: list[int] = []

    def timeout_handler(request: httpx.Request) -> httpx.Response:
        attempts.append(1)
        raise httpx.ReadTimeout("timed out", request=request)

    async def sleeper(delay: float) -> None:
        sleeps.append(delay)

    async with httpx.AsyncClient(transport=httpx.MockTransport(timeout_handler)) as http_client:
        adapter = OpenAICompatibleEmbeddings(
            "paid",
            _embedding_config(embedding_max_retries=1),
            secrets,
            client=http_client,
            sleeper=sleeper,
        )
        with pytest.raises(ProviderError) as timed_out:
            await adapter.embed(EmbeddingRequest(texts=["alpha"]))
    assert timed_out.value.kind == ErrorKind.TIMEOUT.value
    assert timed_out.value.status_code == 504
    assert len(attempts) == 2
    assert len(sleeps) == 1
    assert sleeps[0] > 0

    server_calls: list[int] = []

    def server_handler(request: httpx.Request) -> httpx.Response:
        server_calls.append(1)
        return httpx.Response(503, json={"error": {"message": "upstream overloaded"}})

    async with httpx.AsyncClient(transport=httpx.MockTransport(server_handler)) as http_client:
        adapter = OpenAICompatibleEmbeddings(
            "paid",
            _embedding_config(embedding_max_retries=1),
            secrets,
            client=http_client,
            sleeper=sleeper,
        )
        with pytest.raises(ProviderError) as server_error:
            await adapter.embed(EmbeddingRequest(texts=["alpha"]))
    assert server_error.value.kind == ErrorKind.SERVER.value
    assert server_error.value.status_code == 503
    assert len(server_calls) == 2


async def test_registry_embedding_selection_and_mock_provider(
    tmp_path: Path, config: AppConfig
) -> None:
    config.providers["mock"].embeddings = True
    registry = ProviderRegistry(config, SecretStore(tmp_path / "secrets"))
    try:
        assert registry.embedding_providers() == ["mock"]
        adapter = registry.embedding_provider()
        assert isinstance(adapter, MockEmbeddingProvider)
        assert adapter.provider_id == "mock"
        response = await adapter.embed(EmbeddingRequest(texts=["alpha", "alpha"]))
        assert response.provider == "mock"
        assert response.model == "hash64-v1"
        assert response.dimensions == EMBEDDING_DIMENSIONS
        assert response.vectors[0] == list(hash_embedding("alpha"))
        assert response.vectors[0] == response.vectors[1]
        assert len(response.vectors[0]) == 64

        with pytest.raises(ProviderError) as mismatch:
            await adapter.embed(EmbeddingRequest(texts=["alpha"], dimensions=32))
        assert mismatch.value.kind == ErrorKind.INVALID.value
        assert mismatch.value.status_code == 422

        config.providers["mock"].embeddings = False
        assert registry.embedding_providers() == []
        with pytest.raises(ProviderError) as none:
            registry.embedding_provider()
        assert none.value.kind == ErrorKind.UNSUPPORTED.value
        assert none.value.status_code == 400
        with pytest.raises(ProviderError) as undeclared:
            registry.embedding_provider("mock")
        assert undeclared.value.kind == ErrorKind.UNSUPPORTED.value
        with pytest.raises(ProviderError) as missing:
            registry.embedding_provider("missing")
        assert missing.value.kind == ErrorKind.INVALID.value
    finally:
        await registry.aclose()


async def test_memory_api_provider_embeddings_persist_search_and_reject_unsupported(
    client: AsyncClient, app: FastAPI, config: AppConfig
) -> None:
    csrf, _ = await _signup(client)
    headers = {"x-ops-csrf": csrf}
    state: GatewayState = app.state.gateway
    state.config.providers["mock"].embeddings = True
    project = Path(config.tasks.workspace_root) / "embedded"
    project.mkdir()
    (project / "photosynthesis.md").write_text(
        "Photosynthesis converts light energy into chemical energy.", encoding="utf-8"
    )
    (project / "unrelated.md").write_text("Quarterly budget planning notes.", encoding="utf-8")

    built = await client.post(
        "/v1/ops/memory/index",
        headers=headers,
        json={"root": "embedded", "force": True, "provider": "mock"},
    )
    assert built.status_code == 200, built.text
    body = built.json()
    assert body["embeddings"] == {
        "provider": "mock",
        "model": "hash64-v1",
        "chunks": body["index"]["chunks"],
        "stored": body["index"]["chunks"],
        "dimensions": EMBEDDING_DIMENSIONS,
        "batches": 1,
    }
    assert body["index"]["embedding_providers"] == ["mock"]
    assert body["index"]["embeddings"] == body["index"]["chunks"]
    assert body["index"]["embedding_models"] == ["hash64-v1"]

    searched = await client.post(
        "/v1/ops/memory/index/search",
        headers=headers,
        json={
            "root": "embedded",
            "query": "photosynthesis light energy",
            "top_k": 5,
            "provider": "mock",
        },
    )
    assert searched.status_code == 200, searched.text
    search_body = searched.json()
    assert search_body["semantic"]["provider"] == "mock"
    assert search_body["semantic"]["model"] == "hash64-v1"
    assert search_body["semantic"]["dimensions"] == EMBEDDING_DIMENSIONS
    assert search_body["hits"][0]["path"] == "photosynthesis.md"

    state.config.providers["mock"].embeddings = False
    rejected = await client.post(
        "/v1/ops/memory/index/search",
        headers=headers,
        json={"root": "embedded", "query": "photosynthesis", "provider": "mock"},
    )
    assert rejected.status_code == 400
    assert rejected.json()["error"]["code"] == "unsupported_capability"
