from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ops.hub.ingest.base import IngestReport, now_iso
from ops.hub.sources import SourceDef
from ops.hub.store import DataHubStore


def normalise_score(raw: float, lower: float, upper: float) -> float:
    if upper <= lower:
        return 0.0
    return max(0.0, min(1.0, (float(raw) - float(lower)) / (float(upper) - float(lower))))


def ingest_bench(
    store: DataHubStore,
    fixture: str | Path,
    sources: dict[str, SourceDef],
) -> IngestReport:
    captured = now_iso()
    payload: Any = json.loads(Path(fixture).read_text(encoding="utf-8"))
    items = payload.get("benchmarks", []) if isinstance(payload, dict) else payload
    report = IngestReport(collector="bench", items_seen=len(items))
    for item in items:
        if not isinstance(item, dict):
            continue
        source_id = str(item.get("source_id") or "manual-curated")
        source = sources.get(source_id) or SourceDef(
            source_id=source_id,
            source_type="manual_curated",
            title="Manually curated benchmark",
            url=str(item.get("source_url") or "UNKNOWN"),
            confidence="low",
            trust_level="manual_curated",
        )
        raw_score = item.get("raw_score")
        if raw_score is None:
            report.alerts.append(f"missing score for {item.get('model', 'UNKNOWN')}")
            continue
        lower = float(item.get("lower_bound", 0.0) or 0.0)
        upper = float(item.get("upper_bound", 1.0) or 1.0)
        score = normalise_score(float(raw_score), lower, upper)
        verified_on = str(item.get("observed_at") or captured[:10])
        benchmark_id = f"{source_id}|{item.get('benchmark')}|{item.get('model')}|{verified_on}"
        store.upsert_benchmark(
            benchmark_id,
            name=str(item.get("benchmark") or "UNKNOWN"),
            task_type=str(item.get("task_type") or "code_edit"),
            model_id=str(item.get("model") or "UNKNOWN"),
            score=score,
            source_url=source.url,
            verified_on=verified_on,
            confidence=source.confidence,
        )
        snapshot_id = store.insert_snapshot(
            source.source_id,
            json.dumps(item, sort_keys=True).encode("utf-8"),
            parser="bench.v1",
            parser_version="0.1.0",
            captured_at=captured,
        )
        store.insert_datum(
            snapshot_id,
            kind="benchmark",
            subject=str(item.get("model") or "UNKNOWN"),
            key=f"{item.get('task_type')}|{item.get('benchmark')}",
            value={
                "normalised_score": score,
                "raw_score": raw_score,
                "lower_bound": lower,
                "upper_bound": upper,
                "n_tasks": item.get("n_tasks"),
                "normalisation_method": "bounded_clamp_v1",
            },
            valid_from=verified_on,
            observed_at=verified_on,
            quality=0.9 if source.confidence == "high" else 0.6,
            provenance={
                "source_id": source.source_id,
                "source_url": source.url,
                "snapshot_id": snapshot_id,
                "confidence": source.confidence,
                "trust_level": source.trust_level,
            },
        )
        report.items_written += 1
    return report
