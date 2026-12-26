from __future__ import annotations

import json
from collections.abc import Mapping
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from ops.data.ownership import DEFAULT_WORKSPACE_ID
from ops.disk import rotate_if_needed
from ops.router.classifier import Classification
from ops.router.policy import Candidate, Drop


class DecisionLog:
    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def record(
        self,
        *,
        request_id: str,
        requested_model: str,
        classification: Classification,
        candidates: list[Candidate],
        selected: Candidate | None,
        reason: str,
        plain_reason: str | None = None,
        dropped: list[Drop] | None = None,
        cascade: list[str] | tuple[str, ...] | None = None,
        verification: Mapping[str, Any] | None = None,
        bandit: Mapping[str, Any] | None = None,
        prediction: float | None = None,
        session_id: str | None = None,
        step_index: int = 0,
        switches: list[str] | None = None,
        tokens: int | None = None,
        attempts: int | None = None,
        retries: int | None = None,
        execution: Mapping[str, Any] | None = None,
        workspace_id: str | None = None,
    ) -> dict[str, Any]:
        selected_name = selected.model if selected else "no model"
        entry: dict[str, Any] = {
            "timestamp": datetime.now(UTC).isoformat(),
            "request_id": request_id,
            "session_id": session_id,
            "requested_model": requested_model,
            "classification": classification.as_dict(),
            "candidates": [self._candidate_dict(item) for item in candidates],
            "selected": self._candidate_dict(selected) if selected else None,
            "dropped": [item.as_dict() for item in dropped or []],
            "reason": reason,
            "plain_reason": plain_reason
            or f"Chose {selected_name}: {reason}. No prompt content is stored.",
            "cascade": list(cascade or []),
            "verification": dict(verification) if verification else None,
            "bandit": dict(bandit) if bandit else None,
            "prediction": prediction,
            "step_index": step_index,
            "switches": list(switches or []),
            "tokens": max(0, int(tokens)) if tokens is not None else None,
            "attempts": int(attempts) if attempts is not None else None,
            "retries": int(retries) if retries is not None else None,
            "execution": dict(execution) if execution else None,
            "workspace_id": workspace_id,
        }
        rotate_if_needed(self.path)
        with self.path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(entry, sort_keys=True) + "\n")
        return entry

    @staticmethod
    def _candidate_dict(item: Candidate) -> dict[str, Any]:
        return {
            "provider": item.provider,
            "model": item.model,
            "score": item.score,
            "reason": item.reason,
            "terms": [{"term": name, "value": value} for name, value in item.terms],
            "fit": item.fit,
            "exploration": item.exploration,
        }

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

    @staticmethod
    def _matches_workspace(entry: dict[str, Any], workspace_id: str | None) -> bool:
        if workspace_id is None:
            return True
        value = entry.get("workspace_id")
        if workspace_id == DEFAULT_WORKSPACE_ID:
            return value in (None, workspace_id)
        return value == workspace_id

    def _filtered(self, workspace_id: str | None) -> list[dict[str, Any]]:
        return [item for item in self._read_all() if self._matches_workspace(item, workspace_id)]

    def all(self, *, limit: int = 200, workspace_id: str | None = None) -> list[dict[str, Any]]:
        return self._filtered(workspace_id)[-max(1, limit) :]

    def latest(self, *, count: int = 1, workspace_id: str | None = None) -> list[dict[str, Any]]:
        entries = self._filtered(workspace_id)
        return list(reversed(entries[-max(1, count) :]))

    def session(
        self, session_id: str, *, limit: int = 100, workspace_id: str | None = None
    ) -> list[dict[str, Any]]:
        entries = [
            item for item in self._filtered(workspace_id) if item.get("session_id") == session_id
        ]
        return entries[-max(1, limit) :]

    def request(self, request_id: str, *, workspace_id: str | None = None) -> list[dict[str, Any]]:
        return [
            item for item in self._filtered(workspace_id) if item.get("request_id") == request_id
        ]
