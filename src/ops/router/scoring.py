from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime, time
from typing import Any

from ops.config import RouterConfig
from ops.providers.base import ChatRequest, ModelInfo
from ops.quota.limits import parse_date
from ops.quota.tracker import QuotaTracker
from ops.router.bandit import ThompsonBandit
from ops.router.classifier import Classification
from ops.router.predict import SuccessPredictor
from ops.router.priors import Priors


def _as_float(value: object, default: float) -> float:
    if isinstance(value, bool):
        return default
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        try:
            return float(value)
        except ValueError:
            return default
    return default


@dataclass(frozen=True)
class ScoreBreakdown:
    base: float
    prior: float
    total: float
    reasons: tuple[str, ...]
    terms: tuple[tuple[str, float], ...] = ()

    def as_dict(self) -> dict[str, Any]:
        return {
            "base": self.base,
            "prior": self.prior,
            "total": self.total,
            "reasons": list(self.reasons),
            "terms": [{"term": name, "value": value} for name, value in self.terms],
        }


def base_score(info: ModelInfo, alias: str, request: ChatRequest) -> tuple[float, list[str]]:
    reasons: list[str] = []
    score = info.quality * 2.0
    if info.free:
        score += 0.5
    if info.tools and request.tools:
        score += 0.4
    if alias == "fast":
        score = 1000.0 - min(info.latency_ms, 999.0)
        reasons.append("lowest reported latency")
    elif alias == "cheap":
        score += 1.0 if info.free else -2.0
        reasons.append("free tier preferred")
    elif alias == "private":
        score += 1.0
        reasons.append("local provider")
    else:
        reasons.append("quality and availability")
    return score, reasons


def prior_adjustment(
    base: float,
    best_base: float,
    value: float | None,
    config: RouterConfig,
) -> tuple[float, str | None]:
    if value is None or not config.priors_enabled:
        return 0.0, None
    if abs(best_base - base) > config.tie_epsilon:
        return 0.0, None
    effect = (value - 0.5) * 2.0 * config.max_score_effect
    return effect, f"prior tie-break {value:.3f}"


def quota_pressure(remaining: Mapping[str, Any], *, now: float | None = None) -> float:
    current = now if now is not None else datetime.now(UTC).timestamp()
    used = max(0.0, _as_float(remaining.get("requests_used"), 0.0))
    limit = max(1.0, _as_float(remaining.get("requests_limit"), 1.0))
    reset = _as_float(remaining.get("next_reset"), current)
    seconds = max(0.0, reset - current)
    value = (used / limit) ** 2 * (1.0 + 1.0 / (1.0 + seconds / 3600.0))
    return max(0.0, min(1.0, value))


def expiry_urgency(
    tracker: QuotaTracker,
    provider: str,
    model: str,
    *,
    remaining: Mapping[str, Any] | None = None,
    now: float | None = None,
) -> float:
    rule = tracker.registry.get(provider, model) or tracker.registry.get(provider, "*")
    if rule is None or not rule.expires_at:
        return 0.0
    expiry = parse_date(rule.expires_at)
    if expiry is None:
        return 0.0
    current = now if now is not None else datetime.now(UTC).timestamp()
    deadline = datetime.combine(expiry, time.max, tzinfo=UTC).timestamp()
    hours = max(0.0, (deadline - current) / 3600.0)
    snapshot = remaining if remaining is not None else tracker.remaining(provider, model, now=now)
    used = max(0.0, _as_float(snapshot.get("requests_used"), 0.0))
    limit = max(1.0, _as_float(snapshot.get("requests_limit"), 1.0))
    remaining_fraction = max(0.0, min(1.0, 1.0 - used / limit))
    return max(0.0, min(1.0, remaining_fraction * (24.0 / (hours + 1.0))))


def norm_latency(info: ModelInfo, config: RouterConfig) -> float:
    return max(0.0, min(1.0, info.latency_ms / config.latency_reference_ms))


def norm_cost(info: ModelInfo) -> float:
    if info.free:
        return 0.0
    prices = [value for value in (info.price_in, info.price_out) if value is not None]
    if not prices:
        return 1.0
    return max(0.0, min(1.0, max(prices) / (max(prices) + 0.01)))


def preference_bonus(
    info: ModelInfo,
    alias: str,
    request: ChatRequest,
    config: RouterConfig,
) -> float:
    raw = (request.ops or {}).get("preferences") or []
    preferences = [str(item) for item in raw] if isinstance(raw, list) else [str(raw)]
    bonus = 0.0
    for preference in preferences:
        bonus += config.preference_scores.get(preference, 0.0)
    if alias == "cheap" and info.free:
        bonus += 0.5
    if alias == "fast":
        bonus += max(0.0, 1.0 - norm_latency(info, config))
    return max(-1.0, min(1.0, bonus))


def score_candidate(
    info: ModelInfo,
    classification: Classification,
    alias: str,
    request: ChatRequest,
    priors: Priors,
    config: RouterConfig,
    *,
    best_base: float,
    bandit: ThompsonBandit | None = None,
    predictor: SuccessPredictor | None = None,
    tracker: QuotaTracker | None = None,
    remaining: Mapping[str, Any] | None = None,
    est_tokens: int = 0,
    step_index: int = 0,
    level: int = 0,
) -> ScoreBreakdown:
    base, reasons = base_score(info, alias, request)
    value = priors.get(classification.task_type.value, info.id)
    adjustment, prior_reason = prior_adjustment(base, best_base, value, config)
    if prior_reason:
        reasons.append(prior_reason)

    fit = 0.5
    exploration = 0.0
    if bandit is not None:
        fit = bandit.mean(classification.task_type.value, info.id)
        exploration = bandit.sample(classification.task_type.value, info.id)
    if predictor is not None and predictor.samples > 0:
        fit = predictor.predict(
            classification.task_type.value,
            info.id,
            context_tokens=est_tokens,
            step_index=step_index,
            escalation_level=level,
        )
        reasons.append(f"predicted success {fit:.3f}")
    elif bandit is not None:
        reasons.append(f"bandit fit {fit:.3f}")

    if remaining is None and tracker is not None:
        remaining = tracker.remaining(info.provider, info.id, now=None)
    pressure = quota_pressure(remaining or {})
    urgency = (
        expiry_urgency(tracker, info.provider, info.id, remaining=remaining) if tracker else 0.0
    )
    latency = norm_latency(info, config)
    cost = norm_cost(info)
    preference = preference_bonus(info, alias, request, config)
    if pressure > 0.01:
        reasons.append(f"quota pressure {pressure:.3f}")
    if urgency > 0.01:
        reasons.append(f"expiring quota urgency {urgency:.3f}")

    terms = (
        ("base", base + adjustment),
        ("fit", config.fit * fit),
        ("quota", -config.quota * pressure),
        ("latency", -config.latency * latency),
        ("cost", -config.cost * cost),
        ("preference", config.preference * preference),
        ("expiry", config.expiry * urgency),
        ("explore", config.explore * exploration),
    )
    total = sum(contribution for _, contribution in terms)
    return ScoreBreakdown(base, adjustment, total, tuple(reasons), terms)
