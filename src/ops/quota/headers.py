from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime

MAX_DELAY_SECONDS = 86_400.0
_DURATION = re.compile(r"^(?:(\d+)h)?(?:(\d+)m)?(?:(\d+(?:\.\d+)?)s)?$", re.I)


@dataclass(frozen=True)
class RateLimitHeaders:
    limit_requests: int | None = None
    remaining_requests: int | None = None
    reset_requests_seconds: float | None = None
    limit_tokens: int | None = None
    remaining_tokens: int | None = None
    reset_tokens_seconds: float | None = None
    retry_after_seconds: float | None = None

    @classmethod
    def from_mapping(cls, headers: Mapping[str, str] | None) -> RateLimitHeaders:
        if not headers:
            return cls()
        values = {str(key).lower(): str(value) for key, value in headers.items()}
        return cls(
            limit_requests=_int_header(values.get("x-ratelimit-limit-requests")),
            remaining_requests=_int_header(values.get("x-ratelimit-remaining-requests")),
            reset_requests_seconds=_duration_header(values.get("x-ratelimit-reset-requests")),
            limit_tokens=_int_header(values.get("x-ratelimit-limit-tokens")),
            remaining_tokens=_int_header(values.get("x-ratelimit-remaining-tokens")),
            reset_tokens_seconds=_duration_header(values.get("x-ratelimit-reset-tokens")),
            retry_after_seconds=_retry_after(values.get("retry-after")),
        )

    def as_dict(self) -> dict[str, int | float]:
        return {
            key: value
            for key, value in {
                "limit_requests": self.limit_requests,
                "remaining_requests": self.remaining_requests,
                "reset_requests_seconds": self.reset_requests_seconds,
                "limit_tokens": self.limit_tokens,
                "remaining_tokens": self.remaining_tokens,
                "reset_tokens_seconds": self.reset_tokens_seconds,
                "retry_after_seconds": self.retry_after_seconds,
            }.items()
            if value is not None
        }


def _int_header(value: str | None) -> int | None:
    if value is None:
        return None
    try:
        parsed = int(value.strip())
    except ValueError:
        return None
    return parsed if parsed >= 0 else None


def _duration_header(value: str | None) -> float | None:
    if not value:
        return None
    if value.strip().isdigit():
        return min(float(value.strip()), MAX_DELAY_SECONDS)
    match = _DURATION.match(value.strip())
    if not match:
        return None
    hours = int(match.group(1) or 0)
    minutes = int(match.group(2) or 0)
    seconds = float(match.group(3) or 0)
    return min(hours * 3600 + minutes * 60 + seconds, MAX_DELAY_SECONDS)


def _retry_after(value: str | None) -> float | None:
    if not value:
        return None
    seconds = _duration_header(value)
    if seconds is not None:
        return seconds
    try:
        target = parsedate_to_datetime(value)
    except (TypeError, ValueError, IndexError):
        return None
    if target.tzinfo is None:
        target = target.replace(tzinfo=UTC)
    delta = (target - datetime.now(UTC)).total_seconds()
    return min(max(delta, 0.0), MAX_DELAY_SECONDS)
