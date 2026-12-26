"""Provider-backed embedding persistence and query helpers for the scoped index."""

from __future__ import annotations

from typing import Any

from ops.index.retrieve import IndexStore
from ops.providers.base import ErrorKind, ProviderError
from ops.providers.embeddings import EmbeddingRequest, EmbeddingResponse
from ops.providers.registry import ProviderRegistry


async def build_provider_embeddings(
    index: IndexStore,
    registry: ProviderRegistry,
    *,
    scope: str,
    provider_name: str | None = None,
    model: str | None = None,
    batch_size: int = 64,
) -> dict[str, Any]:
    adapter = registry.embedding_provider(provider_name)
    chunks = index.embedding_inputs(scope)
    if not chunks:
        return {
            "provider": adapter.provider_id,
            "model": model or "",
            "chunks": 0,
            "stored": 0,
            "dimensions": 0,
            "batches": 0,
        }
    size = max(1, min(int(batch_size), 512))
    stored = 0
    dimensions = 0
    actual_model = model or ""
    batches = 0
    for start in range(0, len(chunks), size):
        batch = chunks[start : start + size]
        response = await adapter.embed(
            EmbeddingRequest(texts=[text for _, text in batch], model=model)
        )
        if len(response.vectors) != len(batch):
            raise ProviderError(
                ErrorKind.SERVER,
                "embeddings: provider returned the wrong number of vectors",
                status_code=502,
                provider=adapter.provider_id,
                model=response.model,
            )
        actual_model = response.model
        dimensions = response.dimensions
        stored += index.store_embeddings(
            scope,
            response.model,
            [
                (chunk_id, vector)
                for (chunk_id, _), vector in zip(batch, response.vectors, strict=True)
            ],
        )
        batches += 1
    return {
        "provider": adapter.provider_id,
        "model": actual_model,
        "chunks": len(chunks),
        "stored": stored,
        "dimensions": dimensions,
        "batches": batches,
    }


async def embed_query(
    registry: ProviderRegistry,
    query: str,
    *,
    provider_name: str | None = None,
    model: str | None = None,
) -> EmbeddingResponse:
    adapter = registry.embedding_provider(provider_name)
    return await adapter.embed(EmbeddingRequest(texts=[query], model=model))
