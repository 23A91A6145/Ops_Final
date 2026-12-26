from __future__ import annotations

import hashlib
from email.utils import parsedate_to_datetime
from pathlib import Path
from xml.etree import ElementTree as ET

from ops.hub.ingest.base import IngestReport, now_iso
from ops.hub.sources import SourceDef
from ops.hub.store import DataHubStore

ALLOWED_TAGS = {"model_release", "deprecation", "limit_change", "outage", "other"}


def _localname(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _text(item: ET.Element, name: str) -> str:
    for child in item:
        if _localname(child.tag) == name:
            return "".join(child.itertext()).strip()
    return ""


def _tag(title: str, summary: str) -> str:
    text = f"{title} {summary}".lower()
    if "release" in text or "launch" in text:
        return "model_release"
    if "deprecat" in text or "retire" in text:
        return "deprecation"
    if "limit" in text or "quota" in text:
        return "limit_change"
    if "outage" in text or "incident" in text:
        return "outage"
    return "other"


def ingest_news(
    store: DataHubStore,
    fixture: str | Path,
    source: SourceDef,
) -> IngestReport:
    captured = now_iso()
    raw = Path(fixture).read_bytes()
    upper = raw.upper()
    if b"<!DOCTYPE" in upper or b"<!ENTITY" in upper:
        raise ValueError("XML DTD/ENTITY declarations are rejected")
    snapshot_id = store.insert_snapshot(
        source.source_id,
        raw,
        parser="rss.v1",
        parser_version="0.1.0",
        captured_at=captured,
    )
    root = ET.fromstring(raw)
    items = [node for node in root.iter() if _localname(node.tag) == "item"]
    report = IngestReport(collector="news", items_seen=len(items))
    for item in items:
        title = _text(item, "title")[:300]
        link = _text(item, "link")[:1000]
        guid = _text(item, "guid")[:500]
        summary = _text(item, "description")[:500]
        published = _text(item, "pubDate")
        try:
            observed = (
                parsedate_to_datetime(published).date().isoformat() if published else captured[:10]
            )
        except (TypeError, ValueError):
            observed = captured[:10]
        identity = guid or link or hashlib.sha256(f"{title}|{observed}".encode()).hexdigest()
        subject = f"news:{identity}"
        key = _tag(title, summary)
        if key not in ALLOWED_TAGS:
            key = "other"
        if store.has_datum("news", subject, key):
            continue
        store.insert_datum(
            snapshot_id,
            kind="news",
            subject=subject,
            key=key,
            value={
                "title": title,
                "url": link,
                "summary": summary,
                "published": observed,
                "tag": key,
            },
            valid_from=observed,
            observed_at=observed,
            quality=0.7 if source.confidence == "high" else 0.5,
            provenance={
                "source_id": source.source_id,
                "source_url": source.url,
                "snapshot_id": snapshot_id,
                "parser_version": "0.1.0",
                "content_policy": "short_summary_only",
            },
        )
        report.items_written += 1
    report.alerts.append("content:encoded ignored")
    return report
