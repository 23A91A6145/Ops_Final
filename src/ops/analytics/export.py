"""Aggregate local decisions and build a redacted opt-in export preview."""

from __future__ import annotations

import re
import time
from collections import defaultdict
from datetime import UTC, datetime
from typing import Any

_SECRET_KEY = re.compile(r"(api[_-]?key|token|password|secret|authorization|cookie|prompt)", re.I)
_EMAIL = re.compile(r"[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}")
_ALLOWED_TOP_LEVEL = {
    "schema",
    "generated_at",
    "opt_in",
    "is_estimate",
    "days",
    "totals",
    "success_by_task_model",
    "switches_over_time",
    "quota_utilisation",
    "savings",
    "eta_accuracy",
    "redactions",
}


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


def _timestamp(value: object) -> float | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    return parsed.timestamp()


def build_analytics(
    *,
    decisions: list[dict[str, Any]],
    quotas: list[dict[str, Any]],
    forecasts: list[dict[str, Any]],
    savings: dict[str, Any],
    days: int,
    now: float | None = None,
) -> dict[str, Any]:
    current = time.time() if now is None else float(now)
    cutoff = current - max(1, days) * 86_400.0
    filtered = []
    for entry in decisions:
        stamp = _timestamp(entry.get("timestamp"))
        if stamp is not None and stamp >= cutoff:
            filtered.append(entry)
    success: dict[tuple[str, str], dict[str, int]] = defaultdict(
        lambda: {"attempts": 0, "successes": 0}
    )
    switches_by_day: dict[str, dict[str, int]] = defaultdict(
        lambda: {"requests": 0, "switches": 0, "sessions": 0}
    )
    sessions_by_day: dict[str, set[str]] = defaultdict(set)
    planned: list[float] = []
    observed: list[float] = []
    for entry in filtered:
        classification = entry.get("classification")
        task_type = "other"
        if isinstance(classification, dict):
            task_type = str(classification.get("task_type") or "other")
        selected = entry.get("selected")
        model = str(selected.get("model") or "unknown") if isinstance(selected, dict) else "unknown"
        verification = entry.get("verification")
        if isinstance(verification, dict) and "passed" in verification:
            bucket = success[(task_type, model)]
            bucket["attempts"] += 1
            bucket["successes"] += int(bool(verification.get("passed")))
        stamp = _timestamp(entry.get("timestamp"))
        if stamp is not None:
            day = datetime.fromtimestamp(stamp, tz=UTC).date().isoformat()
            switches_by_day[day]["requests"] += 1
            switches = entry.get("switches")
            if isinstance(switches, list):
                switches_by_day[day]["switches"] += len(switches)
            session = entry.get("session_id")
            if isinstance(session, str) and session:
                sessions_by_day[day].add(session)
        eta = entry.get("eta_p50")
        finished = _timestamp(entry.get("finished_at"))
        if isinstance(eta, (int, float)) and finished is not None:
            planned.append(float(eta))
            observed.append(abs(finished - float(eta)) / 60.0)
    for day, bucket in switches_by_day.items():
        bucket["sessions"] = len(sessions_by_day[day])
    task_model = [
        {
            "task_type": task_type,
            "model": model,
            "attempts": bucket["attempts"],
            "successes": bucket["successes"],
            "success_rate": round(bucket["successes"] / bucket["attempts"], 4)
            if bucket["attempts"]
            else None,
        }
        for (task_type, model), bucket in sorted(success.items())
    ]
    quota_rows = []
    for row in quotas:
        used = _as_int(row.get("requests_used"))
        limit = _as_int(row.get("requests_limit"))
        quota_rows.append(
            {
                "provider": str(row.get("provider") or ""),
                "model": str(row.get("model") or ""),
                "requests_used": used,
                "requests_limit": limit or None,
                "utilisation": round(used / limit, 4) if limit else None,
                "available": bool(row.get("available")),
                "is_estimate": True,
            }
        )
    eta_accuracy = {
        "samples": len(planned),
        "mean_absolute_error_minutes": round(sum(observed) / len(observed), 3)
        if observed
        else None,
        "note": "ETA accuracy requires recorded planned and finished timestamps.",
        "is_estimate": True,
    }
    return {
        "schema": "ops.analytics.v1",
        "generated_at": datetime.fromtimestamp(current, tz=UTC).isoformat(),
        "days": max(1, days),
        "totals": {
            "requests": len(filtered),
            "verified_attempts": sum(bucket["attempts"] for bucket in success.values()),
            "switches": sum(bucket["switches"] for bucket in switches_by_day.values()),
            "models": len({model for _, model in success}),
        },
        "success_by_task_model": task_model,
        "switches_over_time": [
            {"date": day, **bucket} for day, bucket in sorted(switches_by_day.items())
        ],
        "quota_utilisation": quota_rows,
        "savings": savings,
        "eta_accuracy": eta_accuracy,
        "forecasts": forecasts,
        "is_estimate": True,
    }


def sanitize_preview(value: Any) -> Any:
    if isinstance(value, dict):
        result = {}
        for key, item in value.items():
            name = str(key)
            if _SECRET_KEY.search(name):
                result[name] = "[REDACTED]"
            else:
                result[name] = sanitize_preview(item)
        return result
    if isinstance(value, (list, tuple)):
        return [sanitize_preview(item) for item in value]
    if isinstance(value, str):
        return _EMAIL.sub("[REDACTED_EMAIL]", value.replace("\r", "\\r").replace("\n", "\\n"))
    return value


def build_export_preview(
    analytics: dict[str, Any],
    *,
    opt_in: bool,
    generated_at: str | None = None,
) -> dict[str, Any]:
    payload = {
        "schema": "ops.telemetry-preview.v1",
        "generated_at": generated_at or datetime.now(UTC).isoformat(),
        "opt_in": bool(opt_in),
        "is_estimate": True,
        "days": analytics.get("days", 0),
        "totals": analytics.get("totals", {}),
        "success_by_task_model": analytics.get("success_by_task_model", []),
        "switches_over_time": analytics.get("switches_over_time", []),
        "quota_utilisation": analytics.get("quota_utilisation", []),
        "savings": analytics.get("savings", {}),
        "eta_accuracy": analytics.get("eta_accuracy", {}),
        "redactions": [
            "prompt text",
            "API keys and authorization headers",
            "email addresses",
            "raw command output",
        ],
    }
    clean = sanitize_preview(payload)
    return {key: value for key, value in clean.items() if key in _ALLOWED_TOP_LEVEL}
