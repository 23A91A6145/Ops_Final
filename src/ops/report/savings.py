"""Savings report against a documented single-model counterfactual.

Method: every recorded routed call is re-priced as if it had gone to one
always-on baseline model. The actual route is priced from the local catalogue
(free models cost zero). Diverted calls and tokens are those served by any model
other than the baseline. Time saved is ``switches x seconds_saved_per_switch``
and is explicitly an estimate. Missing catalogue prices are treated as zero and
the report is marked as an estimate.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from ops.catalog.store import CatalogStore

METHOD = (
    "counterfactual: all recorded calls priced against one always-on baseline model; "
    "actual calls priced from the local catalogue (free = 0); tokens are gateway "
    "estimates, not provider billed tokens; time saved is switches x configured seconds"
)


def _parse_timestamp(value: object) -> float | None:
    text = str(value or "").strip()
    if not text:
        return None
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    return parsed.timestamp()


def _blended(price_in: float | None, price_out: float | None) -> float:
    return max(0.0, float(price_in or 0.0)) / 2.0 + max(0.0, float(price_out or 0.0)) / 2.0


@dataclass(frozen=True)
class SavingsReport:
    days: int
    calls: int
    diverted_calls: int
    tokens: int
    diverted_tokens: int
    baseline_cost_usd: float
    actual_cost_usd: float
    saved_cost_usd: float
    switches: int
    escalations: int
    time_saved_seconds: float
    top_switch_reasons: tuple[dict[str, object], ...]
    baseline_model: str
    forecast_accuracy: Mapping[str, Any]
    method: str = METHOD
    is_estimate: bool = True

    def as_dict(self) -> dict[str, Any]:
        return {
            "days": self.days,
            "calls": self.calls,
            "diverted_calls": self.diverted_calls,
            "tokens": self.tokens,
            "diverted_tokens": self.diverted_tokens,
            "baseline_cost_usd": round(self.baseline_cost_usd, 6),
            "actual_cost_usd": round(self.actual_cost_usd, 6),
            "saved_cost_usd": round(self.saved_cost_usd, 6),
            "switches": self.switches,
            "escalations": self.escalations,
            "time_saved_seconds": round(self.time_saved_seconds, 2),
            "top_switch_reasons": list(self.top_switch_reasons),
            "baseline_model": self.baseline_model,
            "forecast_accuracy": dict(self.forecast_accuracy),
            "method": self.method,
            "is_estimate": self.is_estimate,
        }


def _fallback_baseline_price(catalog: CatalogStore) -> tuple[float, float]:
    priced = [
        model
        for model in catalog.list_models()
        if not model.free and (model.price_in is not None or model.price_out is not None)
    ]
    if not priced:
        return 0.0, 0.0
    best = max(priced, key=lambda model: _blended(model.price_in, model.price_out))
    return float(best.price_in or 0.0), float(best.price_out or 0.0)


def build_savings_report(
    entries: Sequence[Mapping[str, Any]],
    catalog: CatalogStore,
    *,
    days: int = 7,
    now: datetime | None = None,
    baseline_model: str = "counterfactual-strong",
    baseline_price_in_usd_per_1k: float | None = None,
    baseline_price_out_usd_per_1k: float | None = None,
    seconds_saved_per_switch: float = 45.0,
    forecast_accuracy: Mapping[str, Any] | None = None,
) -> SavingsReport:
    """Build a savings report from recorded routing decision entries."""

    current = (now or datetime.now(UTC)).timestamp()
    cutoff = current - max(1, days) * 86400.0
    if baseline_price_in_usd_per_1k is None or baseline_price_out_usd_per_1k is None:
        fallback_in, fallback_out = _fallback_baseline_price(catalog)
        baseline_in = (
            fallback_in if baseline_price_in_usd_per_1k is None else baseline_price_in_usd_per_1k
        )
        baseline_out = (
            fallback_out if baseline_price_out_usd_per_1k is None else baseline_price_out_usd_per_1k
        )
    else:
        baseline_in, baseline_out = (
            baseline_price_in_usd_per_1k,
            baseline_price_out_usd_per_1k,
        )
    base_price = _blended(baseline_in, baseline_out)

    calls = 0
    diverted = 0
    tokens = 0
    diverted_tokens = 0
    baseline_cost = 0.0
    actual_cost = 0.0
    switches = 0
    escalations = 0
    reasons: Counter[str] = Counter()
    for entry in entries:
        timestamp = _parse_timestamp(entry.get("timestamp"))
        selected = entry.get("selected")
        if timestamp is None or timestamp < cutoff or not isinstance(selected, dict):
            continue
        model_id = str(selected.get("model") or "unknown")
        try:
            entry_tokens = max(0, int(entry.get("tokens") or 0))
        except (TypeError, ValueError):
            entry_tokens = 0
        item_cost = entry_tokens / 1000.0 * base_price
        info = catalog.get(model_id)
        if info is not None and not info.free:
            actual_cost += entry_tokens / 1000.0 * _blended(info.price_in, info.price_out)
        baseline_cost += item_cost
        calls += 1
        tokens += entry_tokens
        if model_id != baseline_model:
            diverted += 1
            diverted_tokens += entry_tokens
        step_switches = entry.get("switches")
        if isinstance(step_switches, list):
            switches += len(step_switches)
            for value in step_switches:
                reason = str(value).split(":", 1)[-1].strip()
                if reason:
                    reasons[reason] += 1
        cascade = entry.get("cascade")
        verification = entry.get("verification")
        if (isinstance(cascade, list) and len(cascade) > 1) or (
            isinstance(verification, dict) and verification.get("passed") is False
        ):
            escalations += 1

    top = tuple({"reason": reason, "count": count} for reason, count in reasons.most_common(5))
    return SavingsReport(
        days=max(1, days),
        calls=calls,
        diverted_calls=diverted,
        tokens=tokens,
        diverted_tokens=diverted_tokens,
        baseline_cost_usd=max(0.0, baseline_cost),
        actual_cost_usd=max(0.0, actual_cost),
        saved_cost_usd=max(0.0, baseline_cost - actual_cost),
        switches=switches,
        escalations=escalations,
        time_saved_seconds=switches * max(0.0, seconds_saved_per_switch),
        top_switch_reasons=top,
        baseline_model=baseline_model,
        forecast_accuracy=dict(forecast_accuracy or {}),
    )
