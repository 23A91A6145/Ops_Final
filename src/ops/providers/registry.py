from __future__ import annotations

from typing import Any

import httpx

from ops.config import AppConfig
from ops.providers.anthropic import AnthropicProvider
from ops.providers.base import ErrorKind, ModelInfo, Provider, ProviderError
from ops.providers.embeddings import (
    EmbeddingProvider,
    MockEmbeddingProvider,
    OpenAICompatibleEmbeddings,
)
from ops.providers.gemini import GeminiProvider
from ops.providers.groq import GroqProvider
from ops.providers.mock import MockProvider
from ops.providers.ollama import OllamaProvider
from ops.providers.openai_compatible import OpenAICompatibleProvider
from ops.providers.openrouter import OpenRouterProvider
from ops.secrets.store import SecretStore


class ProviderRegistry:
    def __init__(self, config: AppConfig, secrets: SecretStore) -> None:
        self.config = config
        self.secrets = secrets
        self.providers: dict[str, Provider] = {}
        self.client = httpx.AsyncClient(
            timeout=httpx.Timeout(30.0, connect=5.0, read=30.0, write=10.0, pool=5.0),
            limits=httpx.Limits(max_keepalive_connections=20, max_connections=100),
            headers={"User-Agent": "ops-adaptive-model-optimizer/0.1"},
        )
        self._compatibles: list[Provider] = []
        self._build()

    def _build(self) -> None:
        for name, provider_config in self.config.providers.items():
            if not provider_config.enabled:
                continue
            kind = provider_config.kind
            provider: Provider
            if kind == "mock":
                self.providers[name] = MockProvider(provider_id=name)
                continue
            if kind == "anthropic":
                provider = AnthropicProvider(
                    name, provider_config, self.secrets, client=self.client
                )
            elif kind == "gemini":
                provider = GeminiProvider(name, provider_config, self.secrets, client=self.client)
            elif kind == "openrouter":
                provider = OpenRouterProvider(
                    name, provider_config, self.secrets, client=self.client
                )
            elif kind == "groq":
                provider = GroqProvider(name, provider_config, self.secrets, client=self.client)
            elif kind == "ollama":
                provider = OllamaProvider(name, provider_config, self.secrets, client=self.client)
            else:
                provider = OpenAICompatibleProvider(
                    name, provider_config, self.secrets, client=self.client
                )
            self._compatibles.append(provider)
            self.providers[name] = provider

    def rebuild(self) -> None:
        """Rebuild adapters from current config without replacing the HTTP client."""

        self.providers.clear()
        self._compatibles.clear()
        self._build()

    def get(self, provider: str) -> Provider:
        try:
            return self.providers[provider]
        except KeyError as exc:
            raise ProviderError(
                "invalid", f"provider not enabled: {provider}", status_code=400
            ) from exc

    def all(self) -> list[Provider]:
        return [self.providers[name] for name in sorted(self.providers)]

    def enabled(self) -> list[str]:
        return sorted(self.providers)

    def models(self) -> list[ModelInfo]:
        result: list[ModelInfo] = []
        for provider in self.all():
            result.extend(provider.capabilities())
        return result

    def find_model(self, model_id: str) -> ModelInfo | None:
        for model in self.models():
            if model.id == model_id or model.id.endswith(f"/{model_id}"):
                return model
        return None

    def health(self) -> dict[str, Any]:
        return {name: provider.health() for name, provider in sorted(self.providers.items())}

    def embedding_providers(self) -> list[str]:
        return sorted(
            name
            for name, provider_config in self.config.providers.items()
            if provider_config.enabled and provider_config.embeddings
        )

    def embedding_provider(self, name: str | None = None) -> EmbeddingProvider:
        selected = name
        if selected is None:
            available = self.embedding_providers()
            if not available:
                raise ProviderError(
                    ErrorKind.UNSUPPORTED,
                    "no enabled provider declares embeddings support",
                    status_code=400,
                )
            selected = available[0]
        provider_config = self.config.providers.get(selected)
        if provider_config is None or not provider_config.enabled:
            raise ProviderError(
                ErrorKind.INVALID,
                f"provider not enabled: {selected}",
                status_code=400,
                provider=selected,
            )
        if not provider_config.embeddings:
            raise ProviderError(
                ErrorKind.UNSUPPORTED,
                f"{selected} does not declare embeddings support",
                status_code=400,
                provider=selected,
            )
        if provider_config.kind == "mock":
            return MockEmbeddingProvider(selected)
        return OpenAICompatibleEmbeddings(
            selected, provider_config, self.secrets, client=self.client
        )

    async def aclose(self) -> None:
        await self.client.aclose()

    def force_mock_error(self, kind: str) -> None:
        for provider in self.providers.values():
            if isinstance(provider, MockProvider):
                provider.force_error(kind)
                return
