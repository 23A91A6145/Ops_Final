from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest
import yaml

from ops.config import AppConfig
from ops.hub.fetch import FixtureFetcher
from ops.hub.ingest.base import now_iso
from ops.hub.ingest.bench import normalise_score
from ops.hub.service import HubService
from ops.hub.store import DataHubStore


def test_hub_run_all_writes_five_kinds(config: AppConfig) -> None:
    service = HubService(config)
    reports = service.run_all()
    assert [report.collector for report in reports] == [
        "catalog",
        "limits",
        "price",
        "bench",
        "news",
    ]
    for kind in ("model", "limit", "price", "benchmark", "news"):
        assert service.store.datums_by_kind(kind), kind
    price_alerts = reports[2].alerts
    assert any("UNKNOWN" in alert for alert in price_alerts)


def test_hub_show_includes_provenance(config: AppConfig) -> None:
    service = HubService(config)
    service.run_all()
    shown = service.show("mock/strong")
    kinds = {item["kind"] for item in shown["items"]}
    assert {"model", "benchmark"}.issubset(kinds)
    for item in shown["items"]:
        assert item["provenance"].get("source_url")


def test_news_fixture_keeps_only_short_summary(config: AppConfig) -> None:
    service = HubService(config)
    service.run_all()
    raw = json.dumps(service.store.datums_by_kind("news"), sort_keys=True)
    assert "Example model release" in raw
    assert "Full article body" not in raw


def test_hub_priors_generated_with_sources(config: AppConfig) -> None:
    service = HubService(config)
    service.run_all()
    payload = yaml.safe_load(Path(config.storage.priors).read_text(encoding="utf-8"))
    assert payload["formula_version"] == "cred_recency_quality_v1"
    entry = next(
        item
        for item in payload["priors"]
        if item["task_type"] == "code_edit" and item["model"] == "mock/strong"
    )
    assert len(entry["sources"]) >= 2
    assert len(entry["inputs"]) >= 2


def test_hub_stale_detects_old_datums(config: AppConfig) -> None:
    service = HubService(config)
    snapshot_id = service.store.insert_snapshot(
        "manual-curated",
        b"old",
        parser="test.v1",
        parser_version="0.1.0",
        captured_at=now_iso(),
    )
    service.store.insert_datum(
        snapshot_id,
        kind="price",
        subject="mock/old",
        key="input_price_usd",
        value=0.0,
        observed_at="2026-01-01",
    )
    assert any(item["subject"] == "mock/old" for item in service.stale())


def test_fixture_fetcher_uses_snapshot_hash(tmp_path: Path) -> None:
    result = FixtureFetcher({"https://example.test/a": b"hello"}).fetch("https://example.test/a")
    assert result.status == 200
    store = DataHubStore(tmp_path / "hub.db")
    store.insert_snapshot(
        "manual-curated",
        result.raw,
        parser="test.v1",
        parser_version="0.1.0",
        captured_at=now_iso(),
    )
    assert store.latest_hash("manual-curated") == hashlib.sha256(b"hello").hexdigest()


def test_normalise_score_clamps_to_unit_interval() -> None:
    assert normalise_score(50, 0, 100) == 0.5
    assert normalise_score(200, 0, 100) == 1.0
    assert normalise_score(-5, 0, 100) == 0.0


def test_schedule_disabled_by_default(config: AppConfig) -> None:
    service = HubService(config)
    assert service.schedule_status() == {"enabled": False, "configured": False}
    with pytest.raises(RuntimeError):
        service.daemon()
    assert service.schedule_on()["enabled"] is True
    assert service.schedule_off()["enabled"] is False
