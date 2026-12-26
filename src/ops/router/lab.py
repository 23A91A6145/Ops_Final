"""Measured Router Lab comparison records.

Each record stores one run of the same prompt against several concrete models.
Prompt text is never written; only its SHA-256 digest and character count are
persisted. Results are measurements from this gateway process, not estimates.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from ops.disk import rotate_if_needed


def task_digest(task: str) -> str:
    return hashlib.sha256(task.encode("utf-8")).hexdigest()


class RouterLab:
    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def record(self, entry: dict[str, Any]) -> dict[str, Any]:
        rotate_if_needed(self.path)
        with self.path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(entry, sort_keys=True) + "\n")
        return entry

    def _read_all(self) -> list[dict[str, Any]]:
        if not self.path.exists():
            return []
        entries: list[dict[str, Any]] = []
        for line in self.path.read_text(encoding="utf-8").splitlines():
            try:
                value = json.loads(line)
            except ValueError:
                continue
            if isinstance(value, dict):
                entries.append(value)
        return entries

    def recent(self, *, limit: int = 10, workspace_id: str | None = None) -> list[dict[str, Any]]:
        entries = self._read_all()
        if workspace_id is not None:
            entries = [item for item in entries if item.get("workspace_id") == workspace_id]
        return list(reversed(entries[-max(1, limit) :]))
