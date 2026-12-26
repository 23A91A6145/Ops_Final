from __future__ import annotations

import json
from typing import Any

from ops.hub.fetch import Fetcher
from ops.hub.ingest.base import IngestReport, now_iso
from ops.hub.sources import SourceDef
from ops.hub.store import DataHubStore
from ops.quota.limits import LimitRegistry, LimitRule


def _source_for(rule: LimitRule, sources: dict[str, SourceDef]) -> SourceDef:
    for source in sources.values():
        if source.url == rule.source_url:
            return source
    return SourceDef(
        source_id="manual-curated",
        source_type="manual_curated",
        title="Manually curated provider limit",
        url=rule.source_url,
        confidence="low",
        trust_level="manual_curated",
    )


def ingest_limits(
    store: DataHubStore,
    registry: LimitRegistry,
    sources: dict[str, SourceDef],
    *,
    live: bool = False,
    fetcher: Fetcher | None = None,
) -> IngestReport:
    captured = now_iso()
    report = IngestReport(collector="limits", items_seen=len(registry.rules))
    report.alerts.extend(registry.warnings())
    for rule in registry.rules:
        source = _source_for(rule, sources)
        raw = json.dumps(rule.__dict__, sort_keys=True).encode("utf-8")
        snapshot_id = store.insert_snapshot(
            source.source_id,
            raw,
            parser="limits.v1",
            parser_version="0.1.0",
            captured_at=captured,
        )
        store.upsert_limit(rule)
        fields: dict[str, Any] = {
            "rpm": rule.rpm,
            "rpd": rule.rpd,
            "tpm": rule.tpm,
            "tpd": rule.tpd,
            "concurrency": rule.concurrency,
            "reset_rule": rule.reset_rule,
            "reset_timezone": rule.reset_timezone,
            "expires_at": rule.expires_at,
        }
        for key, value in fields.items():
            if value is None:
                continue
            store.insert_datum(
                snapshot_id,
                kind="limit",
                subject=rule.model if rule.model != "*" else rule.provider,
                key=f"{rule.provider}.{key}",
                value=value,
                valid_from=captured,
                observed_at=captured,
                quality=0.9 if rule.confidence == "high" else 0.6,
                provenance={
                    "source_id": source.source_id,
                    "source_url": rule.source_url,
                    "snapshot_id": snapshot_id,
                    "verified_on": rule.verified_on,
                    "confidence": rule.confidence,
                },
            )
            report.items_written += 1
    if live and fetcher:
        checked: set[str] = set()
        for rule in registry.rules:
            if rule.source_url in checked:
                continue
            checked.add(rule.source_url)
            result = fetcher.fetch(rule.source_url, source_id="limits-review")
            if result.status != 200:
                report.alerts.append(f"limit source unavailable: {rule.source_url}")
                continue
            previous = store.latest_hash("limits-review")
            import hashlib

            current = hashlib.sha256(result.raw).hexdigest()
            if previous is not None and previous != current:
                report.alerts.append(
                    f"limit source changed; human review required: {rule.source_url}"
                )
            store.insert_snapshot(
                "limits-review",
                result.raw,
                parser="limits-drift.v1",
                parser_version="0.1.0",
                captured_at=captured,
                status="review_required" if previous != current else "ok",
            )
    return report
