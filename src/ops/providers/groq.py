from __future__ import annotations

from typing import Any

import httpx

from ops.config import ProviderConfig
from ops.providers.openai_compatible import OpenAICompatibleProvider
from ops.secrets.store import SecretStore


class GroqProvider(OpenAICompatibleProvider):
    """Groq API adapter.

    Groq is OpenAI-compatible at https://api.groq.com/openai/v1.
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
            config.base_url = "https://api.groq.com/openai/v1"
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
            "notes": "Groq provides low-latency inference on open models",
        }
