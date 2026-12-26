from __future__ import annotations

import json
import random
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ops.config import RouterConfig
from ops.router.priors import Priors

STATS_VERSION = "thompson_beta_v1"


@dataclass
class BanditArm:
    alpha: float
    beta: float
    successes: int = 0
    failures: int = 0

    @property
    def mean(self) -> float:
        total = self.alpha + self.beta
        return self.alpha / total if total > 0 else 0.5

    def as_dict(self) -> dict[str, float | int]:
        return {
            "alpha": self.alpha,
            "beta": self.beta,
            "successes": self.successes,
            "failures": self.failures,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> BanditArm:
        return cls(
            alpha=float(data.get("alpha", 1.0)),
            beta=float(data.get("beta", 1.0)),
            successes=int(data.get("successes", 0)),
            failures=int(data.get("failures", 0)),
        )


class ThompsonBandit:
    def __init__(
        self,
        config: RouterConfig,
        *,
        seed: int = 7,
        priors: Priors | None = None,
        arms: dict[str, BanditArm] | None = None,
    ) -> None:
        self.config = config
        self.seed = seed
        self.priors = priors or Priors([])
        self.arms: dict[str, BanditArm] = arms or {}

    @staticmethod
    def key(task_type: str, model: str) -> str:
        return f"{task_type}|{model}"

    def _base_arm(self, task_type: str, model: str) -> BanditArm:
        value = self.priors.get(task_type, model)
        if value is None:
            value = self.config.default_success
        strength = self.config.bandit_prior_strength
        return BanditArm(
            alpha=1.0 + strength * value,
            beta=1.0 + strength * (1.0 - value),
        )

    def _arm(self, task_type: str, model: str) -> BanditArm:
        key = self.key(task_type, model)
        if key not in self.arms:
            self.arms[key] = self._base_arm(task_type, model)
        return self.arms[key]

    def mean(self, task_type: str, model: str) -> float:
        return self._arm(task_type, model).mean

    def sample(self, task_type: str, model: str) -> float:
        arm = self._arm(task_type, model)
        material = f"{self.seed}|{task_type}|{model}|{arm.alpha:.6f}|{arm.beta:.6f}"
        rng = random.Random(material)
        return max(0.0, min(1.0, rng.betavariate(arm.alpha, arm.beta)))

    def update(self, task_type: str, model: str, success: bool) -> None:
        arm = self._arm(task_type, model)
        if success:
            arm.alpha += 1.0
            arm.successes += 1
        else:
            arm.beta += 1.0
            arm.failures += 1

    def as_dict(self) -> dict[str, Any]:
        return {
            "version": STATS_VERSION,
            "seed": self.seed,
            "prior_strength": self.config.bandit_prior_strength,
            "default_success": self.config.default_success,
            "arms": {key: arm.as_dict() for key, arm in sorted(self.arms.items())},
        }

    def save(self, path: str | Path) -> Path:
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(self.as_dict(), sort_keys=True, indent=2), encoding="utf-8")
        return target

    @classmethod
    def load(
        cls,
        path: str | Path,
        config: RouterConfig,
        *,
        seed: int = 7,
        priors: Priors | None = None,
    ) -> ThompsonBandit:
        source = Path(path)
        if not source.exists():
            return cls(config, seed=seed, priors=priors)
        try:
            raw: Any = json.loads(source.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return cls(config, seed=seed, priors=priors)
        if not isinstance(raw, dict) or raw.get("version") != STATS_VERSION:
            return cls(config, seed=seed, priors=priors)
        arms: dict[str, BanditArm] = {}
        for key, value in raw.get("arms", {}).items():
            if isinstance(value, dict):
                arms[str(key)] = BanditArm.from_dict(value)
        return cls(config, seed=seed, priors=priors, arms=arms)
