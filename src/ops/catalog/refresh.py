from __future__ import annotations

from typing import Any

from ops.catalog.store import CatalogStore
from ops.providers.base import ProviderError
from ops.providers.registry import ProviderRegistry
from ops.telemetry.logging import StructuredLogger


async def refresh_catalog(
    registry: ProviderRegistry,
    store: CatalogStore,
    logger: StructuredLogger,
) -> dict[str, Any]:
    report: dict[str, Any] = {"providers": {}, "models_written": 0}
    collected: list[Any] = []
    for name in registry.enabled():
        provider = registry.get(name)
        try:
            models = await provider.list_models()
        except Exception as exc:
            failure: dict[str, Any] = {
                "status": "failed",
                "error": f"{type(exc).__name__}",
            }
            if isinstance(exc, ProviderError):
                failure["error_kind"] = exc.kind
                logger.warning(
                    "catalog_provider_failed",
                    provider=name,
                    error=type(exc).__name__,
                    kind=exc.kind,
                )
            else:
                logger.warning("catalog_provider_failed", provider=name, error=type(exc).__name__)
            report["providers"][name] = failure
            continue
        collected.extend(models)
        report["providers"][name] = {"status": "ok", "models": len(models)}
        logger.info("catalog_provider_ok", provider=name, models=len(models))
    report["models_written"] = store.upsert_many(collected)
    report["total_models"] = store.count()
    return report
