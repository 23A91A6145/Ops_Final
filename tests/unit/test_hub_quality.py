from __future__ import annotations

import json
import sqlite3
from contextlib import closing
from datetime import date
from pathlib import Path

import pytest

from ops.config import AppConfig
from ops.hub.service import HubService
from ops.hub.validate import validate_hub_seed


def test_repo_seed_data_has_no_errors_and_surfaces_real_warnings() -> None:
    report = validate_hub_seed(
        limits_example=Path("limits.yaml.example"),
        today=date(2026, 12, 22),
    )
    assert report.ok, [issue.__dict__ for issue in report.errors]
    assert report.checked_sources >= 20
    assert report.checked_limits >= 10
    assert report.checked_models >= 3
    assert report.checked_benchmarks >= 4
    codes = {issue.code for issue in report.warnings}
    assert "stale_date" in codes
    assert "unknown_url" in codes
    assert "unknown_price" in codes
    assert "fixture_benchmark_confidence" in codes


def test_validator_detects_errors_separately_from_warnings(tmp_path: Path) -> None:
    seeds = tmp_path / "seed"
    fixtures = tmp_path / "fixtures"
    seeds.mkdir()
    fixtures.mkdir()
    (seeds / "sources.json").write_text(
        json.dumps(
            {
                "sources": [
                    {
                        "source_id": "dup",
                        "source_type": "official_api",
                        "title": "One",
                        "url": "https://example.com/a",
                        "confidence": "bogus",
                        "trust_level": "not_real",
                    },
                    {
                        "source_id": "dup",
                        "source_type": "official_api",
                        "title": "Two",
                        "url": "https://example.com/b",
                        "confidence": "high",
                        "trust_level": "official_api",
                    },
                ]
            }
        ),
        encoding="utf-8",
    )
    (seeds / "limits.yaml").write_text(
        "limits:\n"
        "  - provider: p1\n"
        "    model: '*'\n"
        "    source_url: https://example.com/a\n"
        "    verified_on: not-a-date\n"
        "    confidence: high\n",
        encoding="utf-8",
    )
    (fixtures / "catalog.json").write_text(
        json.dumps({"models": [{"id": "badid", "provider": "p1"}]}),
        encoding="utf-8",
    )
    (fixtures / "bench.json").write_text(
        json.dumps(
            {
                "benchmarks": [
                    {
                        "benchmark": "b1",
                        "task_type": "code_edit",
                        "model": "p1/m1",
                        "raw_score": 2.5,
                        "lower_bound": 0.0,
                        "upper_bound": 1.0,
                        "source_id": "missing-src",
                        "observed_at": "2027-01-01",
                        "confidence": "high",
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    (fixtures / "price.json").write_text(
        json.dumps(
            {
                "prices": [
                    {
                        "model": "p1/m1",
                        "source_id": "dup",
                        "source_url": "https://example.com/p",
                        "input_price_usd": -1.0,
                        "output_price_usd": "UNKNOWN",
                    }
                ]
            }
        ),
        encoding="utf-8",
    )

    report = validate_hub_seed(
        seed_dir=seeds,
        fixtures_dir=fixtures,
        today=date(2026, 12, 22),
    )
    assert not report.ok
    error_codes = {item.code for item in report.errors}
    warning_codes = {item.code for item in report.warnings}
    assert {
        "duplicate_source",
        "invalid_confidence",
        "invalid_trust_level",
        "invalid_date",
        "invalid_model_id",
        "unknown_source",
        "score_out_of_bounds",
        "negative_price",
    }.issubset(error_codes)
    assert {"future_date", "unknown_price"}.issubset(warning_codes)


def test_hub_ingestion_is_idempotent_and_failure_preserves_existing_data(
    config: AppConfig, tmp_path: Path
) -> None:
    service = HubService(config)
    service.run_all()
    with closing(sqlite3.connect(config.storage.data_hub)) as conn:
        first_models = conn.execute("SELECT COUNT(*) FROM model_catalog").fetchone()[0]
        first_limits = conn.execute("SELECT COUNT(*) FROM quota_limits").fetchone()[0]
        first_bench = conn.execute("SELECT COUNT(*) FROM benchmarks").fetchone()[0]

    service.run_all()
    with closing(sqlite3.connect(config.storage.data_hub)) as conn:
        assert conn.execute("SELECT COUNT(*) FROM model_catalog").fetchone()[0] == first_models
        assert conn.execute("SELECT COUNT(*) FROM quota_limits").fetchone()[0] == first_limits
        assert conn.execute("SELECT COUNT(*) FROM benchmarks").fetchone()[0] == first_bench
        runs = conn.execute(
            "SELECT collector, status, started_at FROM ingestion_runs ORDER BY started_at"
        ).fetchall()
        assert len(runs) == 10
        assert all(status == "ok" and "T" in started for _c, status, started in runs)

    broken = tmp_path / "broken_bench.json"
    broken.write_text("{not valid json", encoding="utf-8")
    with pytest.raises(ValueError):
        service.bench(fixture=broken)

    with closing(sqlite3.connect(config.storage.data_hub)) as conn:
        assert conn.execute("SELECT COUNT(*) FROM benchmarks").fetchone()[0] == first_bench
        err_run = conn.execute(
            "SELECT collector, status, error FROM ingestion_runs "
            "WHERE status = 'error' ORDER BY started_at DESC LIMIT 1"
        ).fetchone()
        assert err_run is not None
        assert err_run[0] == "bench"
        assert "JSONDecodeError" in str(err_run[2])
