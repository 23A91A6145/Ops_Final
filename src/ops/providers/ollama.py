from __future__ import annotations

import time
from typing import Any

import httpx

from ops.config import ProviderConfig
from ops.providers.base import ModelInfo
from ops.providers.openai_compatible import OpenAICompatibleProvider
from ops.secrets.store import SecretStore


class OllamaProvider(OpenAICompatibleProvider):
    """Ollama local model adapter.

    Ollama is OpenAI-compatible at http://localhost:11434/v1.
    Models are pulled locally via the Ollama CLI or API.
    """

    def __init__(
        self,
        provider_id: str,
        config: ProviderConfig,
        secrets: SecretStore,
        *,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        if not config.base_url:
            config.base_url = "http://localhost:11434/v1"
        if not config.chat_path:
            config.chat_path = "/chat/completions"
        if not config.models_path:
            config.models_path = "/models"
        super().__init__(provider_id, config, secrets, client=client)

    def health(self) -> dict[str, Any]:
        return {
            "provider": self.provider_id,
            "status": "configured",
            "live": False,
            "base_url": self.config.base_url,
            "model_count": len(self.capabilities()),
            "free": True,
            "feedback_possible": False,
            "capabilities": self.capability_flags(),
            "notes": "Ollama runs models locally; no API key required",
        }

    def _requires_key(self) -> bool:
        # Ollama typically doesn't require an API key for local use
        return False

    def _model_from_raw(self, raw: dict[str, Any]) -> ModelInfo:
        model_id = str(raw.get("name") or raw.get("id") or "unknown")
        details = raw.get("details") or {}
        context = details.get("context_length") or raw.get("context_window")
        return ModelInfo(
            id=f"{self.provider_id}/{model_id}",
            provider=self.provider_id,
            context_window=int(context) if context is not None else self.config.context_window,
            tools=self.config.tools,
            free=True,
            feedback_possible=False,
            quality=self.config.quality,
            latency_ms=self.config.latency_ms,
            fetched_at=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            source_url=self.config.source_url or self.config.base_url,
            raw=raw,
        )
