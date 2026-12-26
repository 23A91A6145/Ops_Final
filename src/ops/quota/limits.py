from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

import yaml


@dataclass(frozen=True)
class LimitRule:
    provider: str
    model: str
    rpm: int | None
    rpd: int | None
    tpm: int | None
    tpd: int | None
    window: str | None
    reset_timezone: str | None
    source_url: str
    verified_on: str
    confidence: str
    notes: str | None = None
    concurrency: int | None = None
    expires_at: str | None = None
    reset_rule: str = "rolling_minute"


def _optional_int(value: Any) -> int | None:
    if value is None or str(value).upper() == "UNKNOWN":
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _optional_str(value: Any) -> str | None:
    if value is None or str(value).upper() == "UNKNOWN":
        return None
    return str(value)


def _reset_rule(value: Any) -> str:
    allowed = {"utc_midnight", "rolling_24h", "rolling_minute", "custom"}
    rule = str(value or "rolling_minute")
    return rule if rule in allowed else "rolling_minute"


def parse_date(value: str) -> date | None:
    try:
        return date.fromisoformat(value)
    except ValueError:
        return None


class LimitRegistry:
    def __init__(self, rules: list[LimitRule]) -> None:
        self.rules = rules

    @classmethod
    def from_yaml(cls, path: str | Path) -> LimitRegistry:
        config_path = Path(path)
        if not config_path.exists():
            return cls([])
        raw: Any = yaml.safe_load(config_path.read_text(encoding="utf-8"))
        rules: list[LimitRule] = []
        if not isinstance(raw, dict):
            return cls(rules)
        for item in raw.get("limits", []):
            if not isinstance(item, dict):
                continue
            rules.append(
                LimitRule(
                    provider=str(item.get("provider", "unknown")),
                    model=str(item.get("model", "*")),
                    rpm=_optional_int(item.get("rpm")),
                    rpd=_optional_int(item.get("rpd")),
                    tpm=_optional_int(item.get("tpm")),
                    tpd=_optional_int(item.get("tpd")),
                    window=_optional_str(item.get("window")),
                    reset_timezone=_optional_str(item.get("reset_timezone")),
                    source_url=str(item.get("source_url", "UNKNOWN")),
                    verified_on=str(item.get("verified_on", "UNKNOWN")),
                    confidence=str(item.get("confidence", "low")),
                    notes=_optional_str(item.get("notes")),
                    concurrency=_optional_int(item.get("concurrency")),
                    expires_at=_optional_str(item.get("expires_at")),
                    reset_rule=_reset_rule(item.get("reset_rule")),
                )
            )
        return cls(rules)

    def get(self, provider: str, model: str) -> LimitRule | None:
        matches = [rule for rule in self.rules if rule.provider == provider]
        for rule in matches:
            if rule.model == model:
                return rule
        for rule in matches:
            if rule.model in {"*", "UNKNOWN", "unknown"}:
                return rule
        return None

    def all(self) -> list[LimitRule]:
        return list(self.rules)

    def warnings(self, *, stale_days: int = 14, today: date | None = None) -> list[str]:
        current = today or datetime.now(UTC).date()
        warnings: list[str] = []
        for rule in self.rules:
            if rule.source_url in {"", "UNKNOWN", "unknown"}:
                warnings.append(f"{rule.provider}/{rule.model}: missing source_url")
            if rule.confidence.lower() not in {"high", "medium", "low"}:
                warnings.append(f"{rule.provider}/{rule.model}: invalid confidence")
            verified = parse_date(rule.verified_on)
            if verified is None:
                warnings.append(f"{rule.provider}/{rule.model}: invalid verified_on")
            elif (current - verified).days > stale_days:
                warnings.append(
                    f"{rule.provider}/{rule.model}: verified_on is "
                    f"{(current - verified).days} days old"
                )
        return warnings
