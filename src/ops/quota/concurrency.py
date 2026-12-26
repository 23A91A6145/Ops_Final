from __future__ import annotations

import threading


class ConcurrencyGuard:
    def __init__(self, limit: int | None) -> None:
        self.limit = max(1, limit) if limit else None
        self.active = 0
        self._lock = threading.Lock()

    @property
    def unlimited(self) -> bool:
        return self.limit is None

    def available(self) -> bool:
        with self._lock:
            return self.limit is None or self.active < self.limit

    def admit(self) -> bool:
        with self._lock:
            if self.limit is not None and self.active >= self.limit:
                return False
            self.active += 1
            return True

    def release(self) -> None:
        with self._lock:
            self.active = max(0, self.active - 1)

    def snapshot(self) -> dict[str, object]:
        with self._lock:
            return {
                "limit": self.limit,
                "active": self.active,
                "available": self.limit is None or self.active < self.limit,
            }
