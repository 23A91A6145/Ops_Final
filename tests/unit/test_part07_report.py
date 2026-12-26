from __future__ import annotations

import importlib.util
import json
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import ModuleType

from ops.catalog.store import CatalogStore
from ops.report.savings import build_savings_report
from ops.router.predict import SuccessRecord

_CALIBRATION_PATH = Path(__file__).resolve().parents[2] / "eval" / "analysis" / "calibration.py"
_SPEC = importlib.util.spec_from_file_location("part07_calibration", _CALIBRATION_PATH)
if _SPEC is None or _SPEC.loader is None:
    raise RuntimeError(f"cannot load calibration module: {_CALIBRATION_PATH}")
_CALIBRATION = importlib.util.module_from_spec(_SPEC)
if isinstance(_CALIBRATION, ModuleType):
    sys.modules[_SPEC.name] = _CALIBRATION
_SPEC.loader.exec_module(_CALIBRATION)
analyse = _CALIBRATION.analyse
load_records = _CALIBRATION.load_records
save_report = _CALIBRATION.save_report


def _entries(now: datetime) -> list[dict[str, object]]:
    stamp = now.isoformat()
    stale = (now - timedelta(days=30)).isoformat()
    return [
        {
            "timestamp": stamp,
            "selected": {"model": "mock/mid", "provider": "mock"},
            "tokens": 1000,
            "switches": ["mock/weak:rate_limit"],
            "cascade": ["L0", "L1"],
            "verification": {"passed": True},
        },
        {
            "timestamp": stamp,
            "selected": {"model": "mock/strong", "provider": "mock"},
            "tokens": 2000,
            "switches": [],
            "cascade": ["L0"],
            "verification": {"passed": False},
        },
        {
            "timestamp": stale,
            "selected": {"model": "mock/mid", "provider": "mock"},
            "tokens": 9000,
            "switches": ["mock/weak:verifier_failed"],
        },
        {"timestamp": stamp, "selected": None, "tokens": 500},
    ]


def test_savings_report_uses_counterfactual_baseline(tmp_path: Path) -> None:
    now = datetime.now(UTC)
    catalog = CatalogStore(tmp_path / "catalog.db")
    report = build_savings_report(
        _entries(now),
        catalog,
        days=7,
        now=now,
        baseline_price_in_usd_per_1k=1.0,
        baseline_price_out_usd_per_1k=1.0,
        seconds_saved_per_switch=60.0,
    )
    assert report.calls == 2
    assert report.diverted_calls == 2
    assert report.tokens == 3000
    assert report.baseline_cost_usd == 3.0
    assert report.saved_cost_usd == 3.0
    assert report.switches == 1
    assert report.escalations == 2
    assert report.time_saved_seconds == 60.0
    assert report.top_switch_reasons[0]["reason"] == "rate_limit"
    assert report.is_estimate is True
    assert report.as_dict()["method"].startswith("counterfactual:")


def test_savings_report_without_configured_baseline_price(tmp_path: Path) -> None:
    now = datetime.now(UTC)
    catalog = CatalogStore(tmp_path / "catalog.db")
    report = build_savings_report(_entries(now), catalog, days=7, now=now)
    assert report.baseline_cost_usd == 0.0
    assert report.saved_cost_usd == 0.0


def _records() -> list[SuccessRecord]:
    return [
        SuccessRecord(
            task_type="tests" if index % 2 else "debug",
            model="mock/mid",
            context_tokens=1000 + index * 10,
            step_index=index % 4,
            escalation_level=0,
            success=index % 3 != 0,
        )
        for index in range(40)
    ]


def test_calibration_analysis_returns_before_after_scores() -> None:
    result = analyse(_records())
    assert result.samples == 40
    assert result.brier_before >= 0.0
    assert result.brier_after >= 0.0
    assert 0.0 <= result.ece_before <= 1.0
    assert len(result.bins) == 10
    assert result.as_dict()["samples"] == 40


def test_calibration_report_writes_png_csv_and_json(tmp_path: Path) -> None:
    records = _records()
    source = tmp_path / "success.json"
    source.write_text(json.dumps([record.__dict__ for record in records]), encoding="utf-8")
    assert len(load_records(source)) == 40
    paths = save_report(records, tmp_path / "out", name="tests")
    assert paths["png"].read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"
    assert "mean_confidence" in paths["csv"].read_text(encoding="utf-8")
    assert "brier_after" in paths["json"].read_text(encoding="utf-8")
