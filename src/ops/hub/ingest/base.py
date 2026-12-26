from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any


@dataclass
class IngestReport:
    collector: str
    items_seen: int = 0
    items_written: int = 0
    alerts: list[str] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return {
            "collector": self.collector,
            "items_seen": self.items_seen,
            "items_written": self.items_written,
            "alerts": self.alerts,
        }


def now_iso() -> str:
    return datetime.now(UTC).isoformat()
