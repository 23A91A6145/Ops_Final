from __future__ import annotations

from datetime import UTC, datetime

from ops.quota.forecast import (
    UsageSample,
    backtest_series,
    exponential_rate,
    forecast_exhaustion,
    probability_of_exhaustion,
)
from ops.quota.limits import LimitRegistry, LimitRule
from ops.quota.tracker import QuotaTracker

NOW = datetime(2026, 12, 1, 12, 0, tzinfo=UTC)


def _rule(rpd: int | None = 10, tpd: int | None = None) -> LimitRule:
    return LimitRule(
        provider="mock",
        model="*",
        rpm=None,
        rpd=rpd,
        tpm=None,
        tpd=tpd,
        window=None,
        reset_timezone=None,
        source_url="https://example.test",
        verified_on="2026-12-01",
        confidence="high",
        reset_rule="utc_midnight",
    )


def test_exponential_rate_smooths_regular_trace() -> None:
    samples = [UsageSample(timestamp=float(hour * 3600), requests=5) for hour in range(6)]
    rate = exponential_rate(samples, alpha=0.5, prior_rate_per_hour=1.0)
    assert 4.5 <= rate.rate_per_hour <= 5.0
    assert rate.cold_start is False
    assert rate.samples == 6


def test_exponential_rate_flags_cold_start() -> None:
    rate = exponential_rate([UsageSample(0.0, 1), UsageSample(60.0, 1)], min_samples=5)
    assert rate.cold_start is True


def test_probability_of_exhaustion_bounds() -> None:
    assert probability_of_exhaustion(0, 10.0, 3600.0) == 1.0
    assert probability_of_exhaustion(10, 0.0, 3600.0) == 0.0
    high = probability_of_exhaustion(5, 20.0, 3600.0)
    low = probability_of_exhaustion(5, 1.0, 3600.0)
    assert 0.0 <= low < high <= 1.0


def test_forecast_uses_observed_rate() -> None:
    tracker = QuotaTracker(LimitRegistry([_rule(rpd=100)]))
    tracker.record("mock", "small")
    tracker.record("mock", "small")
    samples = [UsageSample(timestamp=float(hour * 3600), requests=5) for hour in range(8)]
    forecasts = forecast_exhaustion(
        "mock",
        "small",
        tracker,
        _rule(rpd=100),
        now=NOW,
        samples=samples,
    )
    requests = next(item for item in forecasts if item.kind == "requests")
    assert requests.remaining == 98.0
    assert 4.0 <= requests.rate_per_hour < 5.1
    assert requests.eta_p50 is not None
    assert requests.eta_p90 is not None
    assert requests.eta_p90 > requests.eta_p50
    assert requests.probability_before_reset is not None
    assert requests.cold_start is False


def test_forecast_marks_exhausted_limit() -> None:
    tracker = QuotaTracker(LimitRegistry([_rule(rpd=1)]))
    tracker.record("mock", "small")
    forecasts = forecast_exhaustion("mock", "small", tracker, _rule(rpd=1), now=NOW)
    requests = next(item for item in forecasts if item.kind == "requests")
    assert requests.remaining == 0.0
    assert requests.probability_before_reset == 1.0
    assert requests.exhausts_at is not None


def test_backtest_reports_mae_and_calibration() -> None:
    samples = [UsageSample(timestamp=float(hour * 300), requests=2) for hour in range(40)]
    report = backtest_series(samples, limit=20, min_samples=3, horizon_seconds=3600.0)
    assert report.samples > 0
    assert report.mae_seconds >= 0.0
    assert 0.0 <= report.calibration_error <= 1.0
    assert report.as_dict()["is_estimate"] is True
