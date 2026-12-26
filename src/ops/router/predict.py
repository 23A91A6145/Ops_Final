from __future__ import annotations

import json
import math
import random
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ops.index.embed import hash_embedding

MODEL_VERSION = "logistic_platt_v1"
DIMENSIONS = 68
LEARNING_RATE = 0.08
EPOCHS = 160


@dataclass(frozen=True)
class SuccessRecord:
    task_type: str
    model: str
    context_tokens: int
    step_index: int
    escalation_level: int
    success: bool

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> SuccessRecord:
        return cls(
            task_type=str(data.get("task_type", "other")),
            model=str(data.get("model", "unknown")),
            context_tokens=int(data.get("context_tokens") or 0),
            step_index=int(data.get("step_index") or 0),
            escalation_level=int(data.get("escalation_level") or 0),
            success=bool(data.get("success", False)),
        )


def _features(
    task_type: str,
    model: str,
    context_tokens: int,
    step_index: int,
    escalation_level: int,
) -> tuple[float, ...]:
    categorical = list(hash_embedding(f"{task_type}|{model}"))
    numeric = [
        max(0.0, min(1.0, context_tokens / 8192.0)),
        max(0.0, min(1.0, step_index / 8.0)),
        max(0.0, min(1.0, escalation_level / 3.0)),
        1.0,
    ]
    return tuple(categorical + numeric)


def _sigmoid(value: float) -> float:
    if value >= 0:
        return 1.0 / (1.0 + math.exp(-value))
    exponent = math.exp(value)
    return exponent / (1.0 + exponent)


def _dot(weights: list[float], features: tuple[float, ...]) -> float:
    return sum(weight * value for weight, value in zip(weights, features, strict=False))


class SuccessPredictor:
    def __init__(
        self,
        *,
        weights: list[float] | None = None,
        calibration: tuple[float, float] = (1.0, 0.0),
        seed: int = 7,
        samples: int = 0,
    ) -> None:
        self.weights = weights or [0.0] * DIMENSIONS
        self.calibration = calibration
        self.seed = seed
        self.samples = samples

    def fit(self, records: list[SuccessRecord], *, seed: int = 7) -> SuccessPredictor:
        if not records:
            return self
        rng = random.Random(seed)
        shuffled = list(records)
        rng.shuffle(shuffled)
        held_out = max(1, len(shuffled) // 5) if len(shuffled) >= 10 else 0
        train = shuffled[: len(shuffled) - held_out] if held_out else shuffled
        calibration_rows = shuffled[len(shuffled) - held_out :] if held_out else []
        weights = [0.0] * DIMENSIONS
        for _ in range(EPOCHS):
            rng.shuffle(train)
            for row in train:
                features = _features(
                    row.task_type,
                    row.model,
                    row.context_tokens,
                    row.step_index,
                    row.escalation_level,
                )
                error = _sigmoid(_dot(weights, features)) - (1.0 if row.success else 0.0)
                for index, value in enumerate(features):
                    weights[index] = max(
                        -5.0, min(5.0, weights[index] - LEARNING_RATE * error * value)
                    )
        self.weights = weights
        self.samples = len(records)
        self.seed = seed
        self.calibration = self._fit_calibration(weights, calibration_rows)
        return self

    def _fit_calibration(
        self, weights: list[float], rows: list[SuccessRecord]
    ) -> tuple[float, float]:
        if not rows:
            return (1.0, 0.0)
        best = (1.0, 0.0)
        best_loss = math.inf
        for slope_index in range(5, 16):
            slope = slope_index / 10.0
            for bias_index in range(-5, 6):
                bias = bias_index / 10.0
                loss = 0.0
                for row in rows:
                    raw = self._raw(weights, row)
                    adjusted = max(-30.0, min(30.0, slope * math.log(raw / (1.0 - raw)) + bias))
                    probability = max(1e-6, min(1.0 - 1e-6, _sigmoid(adjusted)))
                    target = 1.0 if row.success else 0.0
                    loss -= target * math.log(probability) + (1 - target) * math.log(
                        1 - probability
                    )
                if loss < best_loss:
                    best_loss = loss
                    best = (slope, bias)
        return best

    def _raw(self, weights: list[float], row: SuccessRecord) -> float:
        features = _features(
            row.task_type,
            row.model,
            row.context_tokens,
            row.step_index,
            row.escalation_level,
        )
        return max(1e-6, min(1.0 - 1e-6, _sigmoid(_dot(weights, features))))

    def predict(
        self,
        task_type: str,
        model: str,
        context_tokens: int = 0,
        step_index: int = 0,
        escalation_level: int = 0,
    ) -> float:
        row = SuccessRecord(
            task_type,
            model,
            context_tokens,
            step_index,
            escalation_level,
            False,
        )
        raw = self._raw(self.weights, row)
        slope, bias = self.calibration
        adjusted = max(-30.0, min(30.0, slope * math.log(raw / (1.0 - raw)) + bias))
        return max(0.0, min(1.0, _sigmoid(adjusted)))

    def metrics(self, records: list[SuccessRecord]) -> dict[str, float]:
        if not records:
            return {"brier": 0.0, "log_loss": 0.0, "ece": 0.0}
        squared = 0.0
        log_loss = 0.0
        bins: dict[int, list[float]] = {index: [] for index in range(10)}
        for row in records:
            probability = self.predict(
                row.task_type,
                row.model,
                row.context_tokens,
                row.step_index,
                row.escalation_level,
            )
            target = 1.0 if row.success else 0.0
            squared += (probability - target) ** 2
            bounded = max(1e-6, min(1.0 - 1e-6, probability))
            log_loss -= target * math.log(bounded) + (1 - target) * math.log(1 - bounded)
            bins[min(9, int(probability * 10))].append(target - probability)
        ece = sum(
            len(values) / len(records) * abs(sum(values) / len(values))
            for values in bins.values()
            if values
        )
        return {
            "brier": squared / len(records),
            "log_loss": log_loss / len(records),
            "ece": ece,
        }

    def as_dict(self) -> dict[str, Any]:
        return {
            "version": MODEL_VERSION,
            "seed": self.seed,
            "samples": self.samples,
            "dimensions": DIMENSIONS,
            "weights": self.weights,
            "calibration": list(self.calibration),
        }

    def save(self, path: str | Path) -> Path:
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(self.as_dict(), sort_keys=True), encoding="utf-8")
        return target

    @classmethod
    def load(cls, path: str | Path) -> SuccessPredictor:
        source = Path(path)
        if not source.exists():
            return cls()
        try:
            raw: Any = json.loads(source.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return cls()
        if not isinstance(raw, dict) or raw.get("version") != MODEL_VERSION:
            return cls()
        weights = [float(value) for value in raw.get("weights", [])]
        if len(weights) != DIMENSIONS:
            return cls()
        calibration_data = raw.get("calibration", [1.0, 0.0])
        if not isinstance(calibration_data, list) or len(calibration_data) != 2:
            calibration_data = [1.0, 0.0]
        return cls(
            weights=weights,
            calibration=(float(calibration_data[0]), float(calibration_data[1])),
            seed=int(raw.get("seed", 7)),
            samples=int(raw.get("samples", 0)),
        )
