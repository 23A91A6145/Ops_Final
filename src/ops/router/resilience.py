"""Bounded retry backoff and per-provider/model circuit breaker state."""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from ops.providers.base import ErrorKind

RETRYABLE_KINDS = {
    ErrorKind.RATE_LIMIT.value,
    ErrorKind.QUOTA_EXHAUSTED.value,
    ErrorKind.SERVER.value,
    ErrorKind.TIMEOUT.value,
}

SAME_CANDIDATE_RETRYABLE = {
    ErrorKind.SERVER.value,
    ErrorKind.TIMEOUT.value,
}

CircuitKey = tuple[str, str]


def backoff_delay(
    attempt: int,
    *,
    base_seconds: float,
    max_seconds: float,
    retry_after: float | None = None,
    retry_after_cap_seconds: float | None = None,
) -> float:
    """Return a bounded retry delay; ``retry_after`` is honored and capped."""

    cap = max(0.0, max_seconds)
    if retry_after is not None and retry_after > 0.0:
        retry_cap = cap if retry_after_cap_seconds is None else max(0.0, retry_after_cap_seconds)
        return min(retry_cap, float(retry_after))
    exponent = max(0, min(int(attempt), 16))
    return min(cap, max(0.0, base_seconds) * (2.0**exponent))


@dataclass(frozen=True)
class CircuitState:
    provider: str
    model: str
    failures: int
    open_until: float | None
    is_open: bool
    retry_in_seconds: float | None

    def as_dict(self) -> dict[str, Any]:
        return {
            "provider": self.provider,
            "model": self.model,
            "failures": self.failures,
            "open_until": self.open_until,
            "is_open": self.is_open,
            "retry_in_seconds": self.retry_in_seconds,
        }


class CircuitBreaker:
    """In-memory circuit breaker keyed by provider and model.

    Failures are counted per candidate. Once the threshold is reached the
    candidate is skipped for the cooldown window. After the cooldown a single
    success closes the circuit; another failure reopens it.
    """

    def __init__(
        self,
        *,
        failure_threshold: int = 3,
        cooldown_seconds: float = 30.0,
        clock: Callable[[], float] | None = None,
    ) -> None:
        self.failure_threshold = max(1, int(failure_threshold))
        self.cooldown_seconds = max(0.0, float(cooldown_seconds))
        self.clock = clock or time.monotonic
        self._failures: dict[CircuitKey, int] = {}
        self._open_until: dict[CircuitKey, float] = {}

    def allow(self, provider: str, model: str) -> bool:
        key = (provider, model)
        until = self._open_until.get(key)
        if until is None:
            return True
        return self.clock() >= until

    def is_open(self, provider: str, model: str) -> bool:
        return not self.allow(provider, model)

    def record_success(self, provider: str, model: str) -> None:
        key = (provider, model)
        self._failures.pop(key, None)
        self._open_until.pop(key, None)

    def record_failure(self, provider: str, model: str) -> bool:
        """Record a failure; return True when the circuit is open."""

        key = (provider, model)
        count = self._failures.get(key, 0) + 1
        self._failures[key] = count
        if count >= self.failure_threshold:
            self._open_until[key] = self.clock() + self.cooldown_seconds
            return True
        return False

    def reset(self, provider: str, model: str) -> None:
        key = (provider, model)
        self._failures.pop(key, None)
        self._open_until.pop(key, None)

    def reset_all(self) -> None:
        self._failures.clear()
        self._open_until.clear()

    def snapshot(self) -> list[dict[str, Any]]:
        now = self.clock()
        keys = sorted(set(self._failures) | set(self._open_until))
        rows: list[dict[str, Any]] = []
        for key in keys:
            until = self._open_until.get(key)
            is_open = until is not None and now < until
            if not is_open and self._failures.get(key, 0) == 0:
                continue
            rows.append(
                CircuitState(
                    provider=key[0],
                    model=key[1],
                    failures=self._failures.get(key, 0),
                    open_until=until if is_open else None,
                    is_open=is_open,
                    retry_in_seconds=round(until - now, 3) if is_open and until else None,
                ).as_dict()
            )
        return rows
