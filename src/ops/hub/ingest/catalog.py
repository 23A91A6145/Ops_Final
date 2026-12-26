from __future__ import annotations

import json
from typing import Any

from ops.hub.ingest.base import IngestReport, now_iso
from ops.hub.sources import SourceDef
from ops.hub.store import DataHubStore
from ops.providers.base import ModelInfo


def ingest_catalog(
    store: DataHubStore,
    models: list[ModelInfo],
    source: SourceDef,
) -> IngestReport:
    captured = now_iso()
    raw = json.dumps(
        [model.model_dump(mode="json") for model in models],
        sort_keys=True,
    ).encode("utf-8")
    snapshot_id = store.insert_snapshot(
        source.source_id,
        raw,
        parser="catalog.v1",
        parser_version="0.1.0",
        captured_at=captured,
    )
    report = IngestReport(collector="catalog", items_seen=len(models))
    for model in models:
        store.upsert_model(
            model,
            source_url=source.url,
            verified_on=captured[:10],
            confidence=source.confidence,
        )
        fields: dict[str, Any] = {
            "provider": model.provider,
            "context_window": model.context_window,
            "tools": model.tools,
            "free": model.free,
            "feedback_possible": model.feedback_possible,
        }
        for key, value in fields.items():
            if value is None:
                continue
            store.insert_datum(
                snapshot_id,
                kind="model",
                subject=model.id,
                key=key,
                value=value,
                valid_from=captured,
                observed_at=captured,
                quality=1.0 if source.confidence == "high" else 0.7,
                provenance={
                    "source_id": source.source_id,
                    "source_url": source.url,
                    "snapshot_id": snapshot_id,
                    "parser_version": "0.1.0",
                },
            )
            report.items_written += 1
    return report
