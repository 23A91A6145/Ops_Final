from __future__ import annotations

import time
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Protocol
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


class Clock(Protocol):
    def wall_utc(self) -> datetime: ...

    def monotonic(self) -> float: ...


class SystemClock:
    def wall_utc(self) -> datetime:
        return datetime.now(UTC)

    def monotonic(self) -> float:
        return time.monotonic()


@dataclass
class FakeClock:
    wall: datetime = field(default_factory=lambda: datetime.now(UTC))
    tick: float = 0.0

    def wall_utc(self) -> datetime:
        return self.wall

    def monotonic(self) -> float:
        return self.tick

    def advance(self, seconds: float) -> None:
        from datetime import timedelta

        self.wall = self.wall + timedelta(seconds=seconds)
        self.tick += seconds


def day_key_for(rule: str, wall: datetime, timezone_name: str | None) -> str:
    if rule == "custom" and timezone_name:
        try:
            return wall.astimezone(ZoneInfo(timezone_name)).date().isoformat()
        except (ZoneInfoNotFoundError, ValueError):
            pass
    return wall.astimezone(UTC).date().isoformat()
