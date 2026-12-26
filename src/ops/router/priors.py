from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

import yaml

from ops.config import RouterConfig
from ops.hub.store import DataHubStore

FORMULA_VERSION = "cred_recency_quality_v1"
_CREDIBILITY = {
    "official_api": 1.0,
    "official_docs": 1.0,
    "official_dataset": 1.0,
    "official_rss": 0.7,
    "paper": 0.7,
    "third_party": 0.4,
    "manual_curated": 0.2,
}


@dataclass(frozen=True)
class Prior:
    task_type: str
    model: str
    value: float
    sources: tuple[str, ...]
    inputs: tuple[dict[str, Any], ...]

    def as_dict(self) -> dict[str, Any]:
        return {
            "task_type": self.task_type,
            "model": self.model,
            "value": self.value,
            "sources": list(self.sources),
            "inputs": list(self.inputs),
        }


class Priors:
    def __init__(self, entries: list[Prior], *, generated_at: str | None = None) -> None:
        self.entries = entries
        self.generated_at = generated_at or datetime.now(UTC).isoformat()
        self._index = {(entry.task_type, entry.model): entry for entry in entries}

    def get(self, task_type: str, model: str) -> float | None:
        entry = self._index.get((task_type, model)) or self._index.get(("unknown", model))
        return entry.value if entry else None

    def as_dict(self) -> dict[str, Any]:
        return {
            "formula_version": FORMULA_VERSION,
            "generated_at": self.generated_at,
            "priors": [entry.as_dict() for entry in self.entries],
        }

    def save(self, path: str | Path) -> Path:
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(yaml.safe_dump(self.as_dict(), sort_keys=False), encoding="utf-8")
        return target

    @classmethod
    def load(cls, path: str | Path) -> Priors:
        source = Path(path)
        if not source.exists():
            return cls([])
        raw: Any = yaml.safe_load(source.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            return cls([])
        entries: list[Prior] = []
        for item in raw.get("priors", []):
            if not isinstance(item, dict):
                continue
            entries.append(
                Prior(
                    task_type=str(item.get("task_type", "unknown")),
                    model=str(item.get("model", "UNKNOWN")),
                    value=max(0.0, min(1.0, float(item.get("value", 0.5)))),
                    sources=tuple(str(source_id) for source_id in item.get("sources", [])),
                    inputs=tuple(item.get("inputs", [])),
                )
            )
        return cls(entries, generated_at=raw.get("generated_at"))


def build_priors(
    store: DataHubStore,
    config: RouterConfig,
    *,
    today: date | None = None,
) -> Priors:
    current = today or datetime.now(UTC).date()
    groups: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for row in store.datums_by_kind("benchmark"):
        try:
            value = json.loads(str(row["value"]))
            provenance = json.loads(str(row["provenance"]))
        except (TypeError, ValueError):
            continue
        score = value.get("normalised_score")
        if score is None:
            continue
        task_type, _, _ = str(row["key"]).partition("|")
        groups.setdefault((task_type, str(row["subject"])), []).append(
            {
                "datum_id": str(row["datum_id"]),
                "source_id": str(provenance.get("source_id", "UNKNOWN")),
                "url": str(provenance.get("source_url", "UNKNOWN")),
                "observed_at": str(row["observed_at"] or "")[:10],
                "trust_level": str(provenance.get("trust_level", "manual_curated")),
                "quality": float(row["quality"] or 0.5),
                "n_tasks": int(value.get("n_tasks") or 0),
                "score": max(0.0, min(1.0, float(score))),
            }
        )

    entries: list[Prior] = []
    for (task_type, model), items in sorted(groups.items()):
        sources = {item["source_id"] for item in items if item["source_id"] != "UNKNOWN"}
        max_tasks = max((item["n_tasks"] for item in items), default=0)
        if len(sources) < config.min_distinct_sources or max_tasks < config.min_tasks:
            continue
        weighted_total = 0.0
        weights_total = 0.0
        detailed: list[dict[str, Any]] = []
        for item in items:
            try:
                observed = date.fromisoformat(item["observed_at"])
                age = max(0, (current - observed).days)
            except ValueError:
                age = 9999
            recency = 0.5 ** (age / config.half_life_days)
            credibility = _CREDIBILITY.get(item["trust_level"], 0.2)
            weight = credibility * recency * max(0.0, min(1.0, item["quality"]))
            weighted_total += item["score"] * weight
            weights_total += weight
            detailed.append(
                {**item, "credibility": credibility, "recency": recency, "weight": weight}
            )
        if weights_total <= 0:
            continue
        entries.append(
            Prior(
                task_type=task_type,
                model=model,
                value=max(0.0, min(1.0, weighted_total / weights_total)),
                sources=tuple(sorted(sources)),
                inputs=tuple(detailed),
            )
        )
    return Priors(entries)
