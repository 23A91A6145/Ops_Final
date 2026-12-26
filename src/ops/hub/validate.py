"""Deterministic data-quality validation for Data Hub seed and fixture files."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

import yaml

from ops.paths import resource_path

VALID_CONFIDENCE = frozenset({"high", "medium", "low", "unknown"})
VALID_TRUST_LEVELS = frozenset(
    {
        "official_api",
        "official_docs",
        "official_rss",
        "official_dataset",
        "third_party",
        "manual_curated",
    }
)
DEFAULT_THRESHOLDS = {
    "limit": 14,
    "price": 7,
    "news": 30,
    "benchmark": 90,
    "model": 90,
}


@dataclass(frozen=True)
class ValidationIssue:
    severity: str  # "error" | "warning"
    code: str
    target: str
    message: str


@dataclass
class ValidationReport:
    errors: list[ValidationIssue] = field(default_factory=list)
    warnings: list[ValidationIssue] = field(default_factory=list)
    checked_sources: int = 0
    checked_limits: int = 0
    checked_models: int = 0
    checked_benchmarks: int = 0
    checked_prices: int = 0

    @property
    def ok(self) -> bool:
        return not self.errors

    def add_error(self, code: str, target: str, message: str) -> None:
        self.errors.append(ValidationIssue("error", code, target, message))

    def add_warning(self, code: str, target: str, message: str) -> None:
        self.warnings.append(ValidationIssue("warning", code, target, message))

    def as_dict(self) -> dict[str, Any]:
        return {
            "ok": self.ok,
            "checked": {
                "sources": self.checked_sources,
                "limits": self.checked_limits,
                "models": self.checked_models,
                "benchmarks": self.checked_benchmarks,
                "prices": self.checked_prices,
            },
            "error_count": len(self.errors),
            "warning_count": len(self.warnings),
            "errors": [item.__dict__ for item in self.errors],
            "warnings": [item.__dict__ for item in self.warnings],
        }


def _check_date(
    raw: Any,
    *,
    field_name: str,
    target: str,
    today: date,
    threshold_days: int,
    report: ValidationReport,
) -> None:
    if not raw or str(raw).upper() == "UNKNOWN":
        report.add_warning("missing_date", target, f"{field_name} is missing or UNKNOWN")
        return
    try:
        parsed = date.fromisoformat(str(raw)[:10])
    except ValueError:
        report.add_error("invalid_date", target, f"{field_name} is not valid ISO date: {raw}")
        return
    age = (today - parsed).days
    if age < 0:
        report.add_warning("future_date", target, f"{field_name} is in the future: {parsed}")
    elif age > threshold_days:
        report.add_warning(
            "stale_date",
            target,
            f"{field_name} {parsed} is {age}d old (threshold {threshold_days}d)",
        )


def _validate_sources(path: Path, report: ValidationReport) -> tuple[set[str], set[str]]:
    if not path.exists():
        report.add_error("missing_file", str(path.name), f"missing source file: {path.name}")
        return set(), set()
    data = json.loads(path.read_text(encoding="utf-8"))
    items = data.get("sources", []) if isinstance(data, dict) else []
    source_ids: set[str] = set()
    source_urls: set[str] = set()
    for item in items:
        if not isinstance(item, dict):
            report.add_error("invalid_record", "sources.json", "source entry must be an object")
            continue
        report.checked_sources += 1
        sid = str(item.get("source_id") or "").strip()
        if not sid:
            report.add_error("missing_field", "sources.json", "source missing source_id")
            continue
        if sid in source_ids:
            report.add_error("duplicate_source", sid, f"duplicate source_id: {sid}")
        source_ids.add(sid)
        for req in ("source_type", "title"):
            if not str(item.get(req) or "").strip():
                report.add_error("missing_field", sid, f"source missing {req}")
        conf = str(item.get("confidence") or "").lower()
        if conf not in VALID_CONFIDENCE:
            report.add_error("invalid_confidence", sid, f"invalid confidence: {conf!r}")
        trust = str(item.get("trust_level") or "")
        if trust not in VALID_TRUST_LEVELS:
            report.add_error("invalid_trust_level", sid, f"invalid trust_level: {trust!r}")
        url = str(item.get("url") or "").strip()
        if not url or url.upper() == "UNKNOWN":
            if trust == "manual_curated":
                report.add_warning("unknown_url", sid, "manual_curated source URL is UNKNOWN")
            else:
                report.add_error("missing_url", sid, "non-curated source missing URL")
        elif not (url.startswith("http://") or url.startswith("https://")):
            report.add_warning("non_http_url", sid, f"source URL is not http(s): {url}")
        else:
            source_urls.add(url)
    return source_ids, source_urls


def _validate_limits(
    path: Path,
    source_urls: set[str],
    today: date,
    report: ValidationReport,
) -> None:
    if not path.exists():
        return
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    items = data.get("limits", []) if isinstance(data, dict) else []
    seen: set[tuple[str, str]] = set()
    for item in items:
        if not isinstance(item, dict):
            report.add_error("invalid_record", path.name, "limit entry must be a mapping")
            continue
        report.checked_limits += 1
        provider = str(item.get("provider") or "").strip()
        model = str(item.get("model") or "").strip()
        target = f"{path.name}:{provider}/{model}"
        if not provider or not model:
            report.add_error("missing_field", target, "limit missing provider or model")
            continue
        key = (provider, model)
        if key in seen:
            report.add_error("duplicate_limit", target, f"duplicate limit for {provider}/{model}")
        seen.add(key)
        conf = str(item.get("confidence") or "").lower()
        if conf not in VALID_CONFIDENCE:
            report.add_error("invalid_confidence", target, f"invalid confidence: {conf!r}")
        _check_date(
            item.get("verified_on"),
            field_name="verified_on",
            target=target,
            today=today,
            threshold_days=DEFAULT_THRESHOLDS["limit"],
            report=report,
        )
        url = str(item.get("source_url") or "").strip()
        if not url:
            report.add_error("missing_url", target, "limit missing source_url")
        elif url.startswith(("http://", "https://")) and source_urls and url not in source_urls:
            report.add_warning(
                "unreferenced_source_url",
                target,
                f"source_url not listed in sources.json: {url}",
            )
        elif not url.startswith(("http://", "https://")):
            report.add_warning("non_http_url", target, f"fixture/local source_url: {url}")


def _validate_catalog(path: Path, report: ValidationReport) -> None:
    if not path.exists():
        return
    data = json.loads(path.read_text(encoding="utf-8"))
    items = data.get("models", []) if isinstance(data, dict) else []
    seen: set[str] = set()
    for item in items:
        if not isinstance(item, dict):
            report.add_error("invalid_record", path.name, "model entry must be an object")
            continue
        report.checked_models += 1
        model_id = str(item.get("id") or "").strip()
        provider = str(item.get("provider") or "").strip()
        target = f"{path.name}:{model_id or 'unknown'}"
        if not model_id or "/" not in model_id or not provider:
            report.add_error("invalid_model_id", target, "model requires provider and provider/id")
            continue
        if model_id in seen:
            report.add_error("duplicate_model", target, f"duplicate model id: {model_id}")
        seen.add(model_id)
        if not item.get("verified_on"):
            report.add_warning("missing_date", target, "catalog model missing verified_on")
        if not item.get("confidence"):
            report.add_warning("missing_confidence", target, "catalog model missing confidence")


def _validate_benchmarks(
    path: Path,
    source_ids: set[str],
    today: date,
    report: ValidationReport,
) -> None:
    if not path.exists():
        return
    data = json.loads(path.read_text(encoding="utf-8"))
    items = data.get("benchmarks", []) if isinstance(data, dict) else []
    seen: set[tuple[str, str, str]] = set()
    for item in items:
        if not isinstance(item, dict):
            report.add_error("invalid_record", path.name, "benchmark entry must be an object")
            continue
        report.checked_benchmarks += 1
        bench = str(item.get("benchmark") or "").strip()
        task_type = str(item.get("task_type") or "").strip()
        model = str(item.get("model") or "").strip()
        target = f"{path.name}:{bench}/{model}"
        if not bench or not task_type or not model or "/" not in model:
            report.add_error("missing_field", target, "benchmark missing required fields")
            continue
        key = (bench, task_type, model)
        if key in seen:
            report.add_error("duplicate_benchmark", target, f"duplicate benchmark record: {key}")
        seen.add(key)
        sid = str(item.get("source_id") or "").strip()
        if sid not in source_ids:
            report.add_error("unknown_source", target, f"unknown source_id: {sid!r}")
        conf = str(item.get("confidence") or "").lower()
        if conf not in VALID_CONFIDENCE:
            report.add_error("invalid_confidence", target, f"invalid confidence: {conf!r}")
        if model.startswith("mock/") and conf in {"high", "medium"}:
            report.add_warning(
                "fixture_benchmark_confidence",
                target,
                "mock fixture benchmark uses external source reference; not a real score",
            )
        _check_date(
            item.get("observed_at"),
            field_name="observed_at",
            target=target,
            today=today,
            threshold_days=DEFAULT_THRESHOLDS["benchmark"],
            report=report,
        )
        try:
            raw_score = float(item["raw_score"])
            low = float(item.get("lower_bound", 0.0))
            high = float(item.get("upper_bound", 1.0))
            if low >= high or not (low <= raw_score <= high):
                report.add_error(
                    "score_out_of_bounds",
                    target,
                    f"raw_score {raw_score} outside [{low}, {high}]",
                )
        except (KeyError, TypeError, ValueError):
            report.add_error("invalid_score", target, "benchmark score or bounds invalid")


def _validate_prices(path: Path, source_ids: set[str], report: ValidationReport) -> None:
    if not path.exists():
        return
    data = json.loads(path.read_text(encoding="utf-8"))
    items = data.get("prices", []) if isinstance(data, dict) else []
    seen: set[str] = set()
    for item in items:
        if not isinstance(item, dict):
            report.add_error("invalid_record", path.name, "price entry must be an object")
            continue
        report.checked_prices += 1
        model = str(item.get("model") or "").strip()
        target = f"{path.name}:{model or 'unknown'}"
        if not model or "/" not in model:
            report.add_error("invalid_model_id", target, "price missing valid provider/model id")
            continue
        if model in seen:
            report.add_error("duplicate_price", target, f"duplicate price for {model}")
        seen.add(model)
        sid = str(item.get("source_id") or "").strip()
        if sid not in source_ids:
            report.add_error("unknown_source", target, f"unknown source_id: {sid!r}")
        if str(item.get("source_url") or "").upper() == "UNKNOWN":
            report.add_warning("unknown_url", target, "price source_url is UNKNOWN")
        for field_name in ("input_price_usd", "output_price_usd"):
            raw = item.get(field_name)
            if raw is None or str(raw).upper() == "UNKNOWN":
                report.add_warning("unknown_price", target, f"{field_name} is UNKNOWN")
                continue
            try:
                if float(raw) < 0:
                    report.add_error("negative_price", target, f"{field_name} cannot be negative")
            except (TypeError, ValueError):
                report.add_error("invalid_price", target, f"{field_name} is invalid: {raw!r}")


def validate_hub_seed(
    *,
    seed_dir: Path | None = None,
    fixtures_dir: Path | None = None,
    limits_example: Path | None = None,
    today: date | None = None,
) -> ValidationReport:
    """Validate Data Hub seed and fixture metadata without modifying any files."""
    report = ValidationReport()
    as_of = today or datetime.now(UTC).date()
    seeds = seed_dir or resource_path("data_hub", "seed")
    fixtures = fixtures_dir or resource_path("data_hub", "fixtures")
    source_ids, source_urls = _validate_sources(seeds / "sources.json", report)
    _validate_limits(seeds / "limits.yaml", source_urls, as_of, report)
    if limits_example is not None:
        _validate_limits(limits_example, source_urls, as_of, report)
    _validate_catalog(fixtures / "catalog.json", report)
    _validate_benchmarks(fixtures / "bench.json", source_ids, as_of, report)
    _validate_prices(fixtures / "price.json", source_ids, report)
    return report
