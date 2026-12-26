from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ops.hub.store import DataHubStore
from ops.paths import resource_path


@dataclass(frozen=True)
class SourceDef:
    source_id: str
    source_type: str
    title: str
    url: str
    confidence: str = "medium"
    trust_level: str = "official_docs"
    license: str | None = None
    notes: str | None = None

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> SourceDef:
        return cls(
            source_id=str(data["source_id"]),
            source_type=str(data["source_type"]),
            title=str(data["title"]),
            url=str(data["url"]),
            confidence=str(data.get("confidence", "medium")),
            trust_level=str(data.get("trust_level", "official_docs")),
            license=data.get("license"),
            notes=data.get("notes"),
        )


def default_sources_path() -> Path:
    return resource_path("data_hub", "seed", "sources.json")


def load_sources(path: str | Path | None = None) -> list[SourceDef]:
    source_path = Path(path) if path else default_sources_path()
    if not source_path.exists():
        return []
    raw: Any = json.loads(source_path.read_text(encoding="utf-8"))
    items = raw.get("sources", []) if isinstance(raw, dict) else raw
    return [SourceDef.from_dict(item) for item in items if isinstance(item, dict)]


def register_sources(
    store: DataHubStore,
    sources: list[SourceDef],
    *,
    fetched_at: str,
    verified_on: str | None = None,
) -> dict[str, SourceDef]:
    indexed: dict[str, SourceDef] = {}
    for source in sources:
        store.upsert_source(
            source.source_id,
            source_type=source.source_type,
            title=source.title,
            url=source.url,
            fetched_at=fetched_at,
            verified_on=verified_on,
            confidence=source.confidence,
            trust_level=source.trust_level,
            license=source.license,
            notes=source.notes,
        )
        indexed[source.source_id] = source
    return indexed
