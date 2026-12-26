from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ops.hub.ingest.base import IngestReport, now_iso
from ops.hub.sources import SourceDef
from ops.hub.store import DataHubStore


def ingest_price(
    store: DataHubStore,
    fixture: str | Path,
    sources: dict[str, SourceDef],
) -> IngestReport:
    captured = now_iso()
    payload: Any = json.loads(Path(fixture).read_text(encoding="utf-8"))
    items = payload.get("prices", []) if isinstance(payload, dict) else payload
    report = IngestReport(collector="price", items_seen=len(items))
    grouped: dict[str, list[bytes]] = {}
    for item in items:
        if not isinstance(item, dict):
            continue
        model_id = str(item.get("model") or "UNKNOWN")
        source_id = str(item.get("source_id") or "manual-curated")
        source = sources.get(source_id) or SourceDef(
            source_id=source_id,
            source_type="manual_curated",
            title="Manually curated price",
            url=str(item.get("source_url") or "UNKNOWN"),
            confidence="low",
            trust_level="manual_curated",
        )
        raw = json.dumps(item, sort_keys=True).encode("utf-8")
        grouped.setdefault(source_id, []).append(raw)
        snapshot_id = store.insert_snapshot(
            source.source_id,
            raw,
            parser="price.v1",
            parser_version="0.1.0",
            captured_at=captured,
        )
        for key in ("input_price_usd", "output_price_usd"):
            value = item.get(key)
            if value is None or str(value).upper() == "UNKNOWN":
                report.alerts.append(f"UNKNOWN {key} for {model_id}")
                continue
            store.insert_datum(
                snapshot_id,
                kind="price",
                subject=model_id,
                key=key,
                value=value,
                unit="usd_per_token",
                valid_from=captured,
                observed_at=captured,
                quality=0.8 if source.confidence == "high" else 0.5,
                provenance={
                    "source_id": source.source_id,
                    "source_url": source.url,
                    "snapshot_id": snapshot_id,
                    "account_context": item.get("account_context"),
                },
            )
            report.items_written += 1
    return report
