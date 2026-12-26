"""Exhaustion forecasting with exponential smoothing and backtesting.

The request rate is smoothed with a simple exponentially weighted moving
average over inter-arrival windows. Every forecast is an estimate and carries a
cold-start flag until enough samples exist.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from ops.quota.limits import LimitRule
from ops.quota.tracker import QuotaTracker


def _as_int(value: object) -> int:
    if isinstance(value, bool):
        return 0
    if isinstance(value, (int, float)):
        return int(value)
    if isinstance(value, str):
        try:
            return int(value)
        except ValueError:
            return 0
    return 0


def _as_float_or_none(value: object) -> float | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        try:
            return float(value)
        except ValueError:
            return None
    return None


@dataclass(frozen=True)
class UsageSample:
    """A usage observation: ``requests`` arrived at ``timestamp``."""

    timestamp: float
    requests: int = 1


@dataclass(frozen=True)
class RateEstimate:
    rate_per_hour: float
    samples: int
    window_seconds: float
    cold_start: bool


@dataclass(frozen=True)
class Forecast:
    provider: str
    model: str
    kind: str
    remaining: float | None
    exhausts_at: float | None
    confidence: str
    rate_per_hour: float = 0.0
    eta_p50: float | None = None
    eta_p90: float | None = None
    probability_before_reset: float | None = None
    cold_start: bool = True
    window_seconds: float = 0.0

    def as_dict(self) -> dict[str, Any]:
        return {
            "provider": self.provider,
            "model": self.model,
            "kind": self.kind,
            "remaining": self.remaining,
            "exhausts_at": self.exhausts_at,
            "confidence": self.confidence,
            "rate_per_hour": round(self.rate_per_hour, 4),
            "eta_p50": self.eta_p50,
            "eta_p90": self.eta_p90,
            "probability_before_reset": (
                round(self.probability_before_reset, 4)
                if self.probability_before_reset is not None
                else None
            ),
            "cold_start": self.cold_start,
            "window_seconds": round(self.window_seconds, 3),
            "is_estimate": True,
        }


@dataclass(frozen=True)
class BacktestReport:
    samples: int
    mae_seconds: float
    calibration_error: float
    bins: tuple[dict[str, float], ...]
    cold_start_fraction: float

    def as_dict(self) -> dict[str, Any]:
        return {
            "samples": self.samples,
            "mae_seconds": round(self.mae_seconds, 2),
            "calibration_error": round(self.calibration_error, 4),
            "bins": [dict(item) for item in self.bins],
            "cold_start_fraction": round(self.cold_start_fraction, 4),
            "is_estimate": True,
        }


def exponential_rate(
    samples: Sequence[UsageSample],
    *,
    alpha: float = 0.3,
    prior_rate_per_hour: float = 1.0,
    min_samples: int = 3,
) -> RateEstimate:
    """Exponentially smooth the request rate from ordered usage samples."""

    ordered = sorted(samples, key=lambda item: item.timestamp)
    rate = max(0.0, prior_rate_per_hour)
    windows = 0
    for previous, current in zip(ordered, ordered[1:], strict=False):
        delta = current.timestamp - previous.timestamp
        if delta <= 0:
            continue
        observed = max(0, current.requests) / (delta / 3600.0)
        rate = alpha * observed + (1.0 - alpha) * rate
        windows += 1
    span = (ordered[-1].timestamp - ordered[0].timestamp) if len(ordered) > 1 else 0.0
    return RateEstimate(
        rate_per_hour=max(0.0, rate),
        samples=len(ordered),
        window_seconds=max(0.0, span),
        cold_start=len(ordered) < max(1, min_samples) or windows == 0,
    )


def _poisson_cdf(k: int, mean: float) -> float:
    if k < 0:
        return 0.0
    if mean <= 0:
        return 1.0
    term = math.exp(-mean)
    total = term
    for value in range(1, k + 1):
        term *= mean / value
        total += term
    return min(1.0, total)


def probability_of_exhaustion(remaining: float, rate_per_hour: float, seconds: float) -> float:
    """P(at least ``remaining`` arrivals within ``seconds``) under a Poisson model."""

    if remaining <= 0:
        return 1.0
    if seconds <= 0 or rate_per_hour <= 0:
        return 0.0
    mean = rate_per_hour * seconds / 3600.0
    needed = int(math.ceil(remaining))
    return max(0.0, min(1.0, 1.0 - _poisson_cdf(needed - 1, mean)))


def _confidence(samples: int, cold_start: bool, has_limit: bool) -> str:
    if not has_limit:
        return "low"
    if cold_start:
        return "low"
    if samples >= 20:
        return "high"
    return "medium"


def forecast_exhaustion(
    provider: str,
    model: str,
    tracker: QuotaTracker,
    rule: LimitRule | None,
    *,
    now: datetime | None = None,
    samples: Sequence[UsageSample] = (),
    alpha: float = 0.3,
    min_samples: int = 3,
    prior_rate_per_hour: float = 1.0,
    p90_rate_factor: float = 0.65,
) -> list[Forecast]:
    """Forecast daily request and token exhaustion for one model."""

    current = now or datetime.now(UTC)
    remaining = tracker.remaining(provider, model)
    rate = exponential_rate(
        samples,
        alpha=alpha,
        prior_rate_per_hour=prior_rate_per_hour,
        min_samples=min_samples,
    )
    results: list[Forecast] = []
    kinds = [
        ("requests", rule.rpd if rule else None, remaining.get("requests_used")),
        ("tokens", rule.tpd if rule else None, remaining.get("tokens_used")),
    ]
    reset_at = _as_float_or_none(remaining.get("next_reset"))
    for kind, limit, used in kinds:
        if limit is None:
            continue
        left = max(0, int(limit) - _as_int(used))
        eta_p50: float | None = None
        eta_p90: float | None = None
        probability: float | None = None
        if left == 0:
            eta_p50 = current.timestamp()
            eta_p90 = current.timestamp()
            probability = 1.0
        elif rate.rate_per_hour > 0:
            eta_p50 = current.timestamp() + left / rate.rate_per_hour * 3600.0
            slower = max(1e-6, rate.rate_per_hour * max(0.01, p90_rate_factor))
            eta_p90 = current.timestamp() + left / slower * 3600.0
            if reset_at is not None:
                probability = probability_of_exhaustion(
                    float(left), rate.rate_per_hour, max(0.0, reset_at - current.timestamp())
                )
        results.append(
            Forecast(
                provider=provider,
                model=model,
                kind=kind,
                remaining=float(left),
                exhausts_at=(current.timestamp() if left == 0 else reset_at),
                confidence=_confidence(rate.samples, rate.cold_start, True),
                rate_per_hour=rate.rate_per_hour,
                eta_p50=eta_p50,
                eta_p90=eta_p90,
                probability_before_reset=probability,
                cold_start=rate.cold_start,
                window_seconds=rate.window_seconds,
            )
        )
    return results


def backtest_series(
    series: Sequence[UsageSample],
    limit: int,
    *,
    alpha: float = 0.3,
    min_samples: int = 3,
    prior_rate_per_hour: float = 1.0,
    horizon_seconds: float = 6 * 3600.0,
    bin_count: int = 10,
) -> BacktestReport:
    """Backtest p50 ETA against actual exhaustion on a replayed usage trace."""

    ordered = sorted(series, key=lambda item: item.timestamp)
    cumulative = 0
    actual_index: int | None = None
    for index, sample in enumerate(ordered):
        cumulative += max(0, sample.requests)
        if cumulative >= limit:
            actual_index = index
            break
    predictions: list[tuple[float, float, float]] = []
    cold = 0
    for index in range(max(1, min_samples), len(ordered)):
        if actual_index is None or index >= actual_index:
            break
        used = sum(max(0, item.requests) for item in ordered[: index + 1])
        remaining = max(0, limit - used)
        rate = exponential_rate(
            ordered[: index + 1],
            alpha=alpha,
            prior_rate_per_hour=prior_rate_per_hour,
            min_samples=min_samples,
        )
        if rate.cold_start:
            cold += 1
        if rate.rate_per_hour <= 0:
            continue
        predicted_seconds = remaining / rate.rate_per_hour * 3600.0
        actual_seconds = ordered[actual_index].timestamp - ordered[index].timestamp
        probability = probability_of_exhaustion(remaining, rate.rate_per_hour, horizon_seconds)
        observed = 1.0 if actual_seconds <= horizon_seconds else 0.0
        predictions.append((predicted_seconds, actual_seconds, probability - observed))
    total = len(predictions)
    if total == 0:
        return BacktestReport(0, 0.0, 0.0, (), 0.0)
    mae = sum(abs(pred - actual) for pred, actual, _ in predictions) / total
    bins: dict[int, list[float]] = {}
    for _, _, residual in predictions:
        bucket = min(bin_count - 1, int(abs(residual) * bin_count))
        bins.setdefault(bucket, []).append(residual)
    calibration = sum(
        abs(sum(values) / len(values)) * len(values) / total for values in bins.values()
    )
    return BacktestReport(
        samples=total,
        mae_seconds=mae,
        calibration_error=calibration,
        bins=tuple(
            {
                "bucket": float(bucket),
                "count": float(len(values)),
                "mean_residual": sum(values) / len(values),
            }
            for bucket, values in sorted(bins.items())
        ),
        cold_start_fraction=cold / total,
    )
