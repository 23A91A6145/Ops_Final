from __future__ import annotations

import time
from typing import Any

import httpx

from ops.config import ProviderConfig
from ops.providers.base import ModelInfo
from ops.providers.openai_compatible import OpenAICompatibleProvider
from ops.secrets.store import SecretStore


class OpenRouterProvider(OpenAICompatibleProvider):
    """OpenRouter API adapter.

    OpenRouter is OpenAI-compatible at https://openrouter.ai/api/v1.
    Routes requests through OpenRouter's model router.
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
            config.base_url = "https://openrouter.ai/api/v1"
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
            "free": self.config.free,
            "feedback_possible": self.config.feedback_possible,
            "capabilities": self.capability_flags(),
            "notes": "OpenRouter aggregates multiple upstream providers",
        }

    def _model_from_raw(self, raw: dict[str, Any]) -> ModelInfo:
        model_id = str(raw.get("id") or raw.get("name") or "unknown")
        pricing = raw.get("pricing") or {}
        context = raw.get("context_length") or raw.get("context_window")
        return ModelInfo(
            id=f"{self.provider_id}/{model_id}",
            provider=self.provider_id,
            context_window=int(context) if context is not None else self.config.context_window,
            tools=self.config.tools,
            free=self.config.free or bool(raw.get("is_free")),
            feedback_possible=self.config.feedback_possible,
            price_in=self._as_float(pricing.get("prompt")) if isinstance(pricing, dict) else None,
            price_out=self._as_float(pricing.get("completion"))
            if isinstance(pricing, dict)
            else None,
            quality=self.config.quality,
            latency_ms=self.config.latency_ms,
            fetched_at=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            source_url=self.config.source_url or self.config.base_url,
            raw=raw,
        )

    def _as_float(self, value: Any) -> float | None:
        try:
            return float(value) if value is not None else None
        except (TypeError, ValueError):
            return None
