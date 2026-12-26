from __future__ import annotations

import json
import random
import time
import uuid
from collections.abc import Callable
from pathlib import Path
from typing import Any

from ops.config import AppConfig
from ops.disk import rotate_if_needed
from ops.gateway.state import GatewayState
from ops.hub.ingest.base import IngestReport, now_iso
from ops.hub.ingest.bench import ingest_bench
from ops.hub.ingest.catalog import ingest_catalog
from ops.hub.ingest.limits import ingest_limits
from ops.hub.ingest.news import ingest_news
from ops.hub.ingest.price import ingest_price
from ops.hub.sources import SourceDef, load_sources, register_sources
from ops.hub.store import DataHubStore
from ops.paths import resource_path
from ops.quota.limits import LimitRegistry
from ops.router.priors import Priors, build_priors


class HubService:
    def __init__(self, config: AppConfig, state: GatewayState | None = None) -> None:
        self.config = config
        self.state = state or GatewayState(config)
        self.store = DataHubStore(config.storage.data_hub)
        self.fixture_dir = resource_path("data_hub", "fixtures")

    def _sources(self) -> dict[str, SourceDef]:
        sources = load_sources()
        return register_sources(self.store, sources, fetched_at=now_iso())

    def _run(self, collector: str, action: Callable[[], IngestReport]) -> IngestReport:
        run_id = f"run-{uuid.uuid4().hex}"
        started = now_iso()
        self.store.start_run(run_id, collector, started)
        try:
            report = action()
            self.store.finish_run(
                run_id,
                finished_at=now_iso(),
                status="ok",
                items_seen=report.items_seen,
                items_written=report.items_written,
                error="; ".join(report.alerts)[:300] or None,
            )
            self._log_report(report)
            return report
        except Exception as exc:
            self.store.finish_run(
                run_id,
                finished_at=now_iso(),
                status="error",
                items_seen=0,
                items_written=0,
                error=f"{type(exc).__name__}: {exc}",
            )
            raise

    def _log_report(self, report: IngestReport) -> None:
        path = Path(self.config.storage.collector_log)
        path.parent.mkdir(parents=True, exist_ok=True)
        record = {"timestamp": now_iso(), **report.as_dict()}
        rotate_if_needed(path)
        with path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(record, sort_keys=True) + "\n")

    def catalog(self, *, fixture: Path | None = None) -> IngestReport:
        sources = self._sources()
        path = fixture or self.fixture_dir / "catalog.json"
        payload = json.loads(path.read_text(encoding="utf-8"))
        from ops.providers.base import ModelInfo

        models = [ModelInfo.model_validate(item) for item in payload.get("models", [])]
        source = sources.get("opencode-public") or next(iter(sources.values()))
        return self._run("catalog", lambda: ingest_catalog(self.store, models, source))

    def limits(self, *, fixture: Path | None = None) -> IngestReport:
        sources = self._sources()
        path = fixture or resource_path("data_hub", "seed", "limits.yaml")
        registry = LimitRegistry.from_yaml(path)
        return self._run("limits", lambda: ingest_limits(self.store, registry, sources))

    def price(self, *, fixture: Path | None = None) -> IngestReport:
        sources = self._sources()
        path = fixture or self.fixture_dir / "price.json"
        return self._run("price", lambda: ingest_price(self.store, path, sources))

    def bench(self, *, fixture: Path | None = None) -> IngestReport:
        sources = self._sources()
        path = fixture or self.fixture_dir / "bench.json"
        return self._run("bench", lambda: ingest_bench(self.store, path, sources))

    def news(self, *, fixture: Path | None = None) -> IngestReport:
        sources = self._sources()
        path = fixture or self.fixture_dir / "news.xml"
        source = sources.get("openai-news") or next(iter(sources.values()))
        return self._run("news", lambda: ingest_news(self.store, path, source))

    def priors(self) -> Priors:
        result = build_priors(self.store, self.config.router)
        result.save(self.config.storage.priors)
        return result

    def run_all(self) -> list[IngestReport]:
        reports = [self.catalog(), self.limits(), self.price(), self.bench(), self.news()]
        self.priors()
        return reports

    def show(self, model: str) -> dict[str, Any]:
        rows = self.store.provenance(model)
        return {
            "model": model,
            "items": [
                {
                    "kind": row["kind"],
                    "subject": row["subject"],
                    "key": row["key"],
                    "value": json.loads(row["value"]),
                    "observed_at": row["observed_at"],
                    "provenance": json.loads(row["provenance"]),
                }
                for row in rows
            ],
        }

    def stale(self) -> list[dict[str, Any]]:
        thresholds = {"limit": 14, "price": 7, "news": 30, "benchmark": 90, "model": 90}
        return self.store.stale(thresholds, today=now_iso()[:10])

    def schedule_path(self) -> Path:
        return Path(self.config.collector.config_file)

    def schedule_on(self) -> dict[str, Any]:
        path = self.schedule_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        report = {
            "enabled": True,
            "updated_at": now_iso(),
            "domain_delay_seconds": self.config.collector.domain_delay_seconds,
            "max_workers": self.config.collector.max_workers,
            "note": "manual/offline default; run 'ops hub schedule daemon' to start",
        }
        path.write_text(json.dumps(report, indent=2), encoding="utf-8")
        return report

    def schedule_off(self) -> dict[str, Any]:
        path = self.schedule_path()
        report = {"enabled": False, "updated_at": now_iso()}
        path.write_text(json.dumps(report, indent=2), encoding="utf-8")
        return report

    def schedule_status(self) -> dict[str, Any]:
        path = self.schedule_path()
        if not path.exists():
            return {"enabled": False, "configured": False}
        return {"configured": True, **json.loads(path.read_text(encoding="utf-8"))}

    def daemon(self, *, once: bool = False) -> dict[str, Any]:
        status = self.schedule_status()
        if not status.get("enabled") and not once:
            raise RuntimeError("collector is disabled; run 'ops hub schedule on' first")
        interval = 3600.0
        reports: list[dict[str, Any]] = []
        while True:
            started = time.monotonic()
            reports.extend(report.as_dict() for report in self.run_all())
            if once:
                break
            jitter = random.uniform(0.0, min(300.0, interval * 0.1))
            elapsed = time.monotonic() - started
            time.sleep(max(1.0, interval + jitter - elapsed))
        return {"runs": len(reports), "reports": reports}
