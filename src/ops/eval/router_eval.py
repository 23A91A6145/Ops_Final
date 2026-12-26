from __future__ import annotations

import hashlib
import json
import random
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ops.config import RouterConfig
from ops.router.bandit import ThompsonBandit

TASK_TYPES = ("tests", "debug", "refactor")


@dataclass(frozen=True)
class SimulationReport:
    seed: int
    tasks: int
    best_models: dict[str, str]
    regret: dict[str, float]
    tasks_per_quota: dict[str, float]
    successes: dict[str, int]
    attempts: dict[str, int]

    def as_dict(self) -> dict[str, Any]:
        return {
            "seed": self.seed,
            "tasks": self.tasks,
            "best_models": self.best_models,
            "regret": self.regret,
            "tasks_per_quota": self.tasks_per_quota,
            "successes": self.successes,
            "attempts": self.attempts,
        }


def _seed_for(seed: int, *parts: str) -> int:
    material = "|".join([str(seed), *parts]).encode("utf-8")
    return int.from_bytes(hashlib.sha256(material).digest()[:4], "big")


def _simulate(
    *,
    seed: int,
    tasks_per_type: int,
    success_rates: dict[str, float],
    policies: tuple[str, ...],
) -> SimulationReport:
    config = RouterConfig()
    arms = tuple(sorted(success_rates))
    best_by_task = {task: max(arms, key=lambda model: success_rates[model]) for task in TASK_TYPES}
    regret = {policy: 0.0 for policy in policies}
    successes = {policy: 0 for policy in policies}
    attempts = {policy: 0 for policy in policies}
    best_models: dict[str, str] = {}

    for policy in policies:
        bandit = ThompsonBandit(config, seed=_seed_for(seed, policy))
        for task in TASK_TYPES:
            best_rate = success_rates[best_by_task[task]]
            for index in range(tasks_per_type):
                if policy == "bandit":
                    chosen = max(arms, key=lambda model: bandit.sample(task, model))
                elif policy == "round_robin":
                    chosen = arms[index % len(arms)]
                elif policy == "fixed_order":
                    chosen = arms[0]
                elif policy == "greedy_posterior":
                    chosen = max(arms, key=lambda model: bandit.mean(task, model))
                else:
                    chosen = arms[0]
                uniform = random.Random(_seed_for(seed, policy, task, str(index))).random()
                reward = uniform < success_rates[chosen]
                if policy in {"bandit", "greedy_posterior"}:
                    bandit.update(task, chosen, reward)
                regret[policy] += best_rate - success_rates[chosen]
                successes[policy] += int(reward)
                attempts[policy] += 1
            if policy == "bandit":
                best_models[task] = max(arms, key=lambda model: bandit.mean(task, model))
    total = tasks_per_type * len(TASK_TYPES)
    return SimulationReport(
        seed=seed,
        tasks=total,
        best_models=best_models,
        regret={key: round(value / max(1, total), 4) for key, value in regret.items()},
        tasks_per_quota={
            key: round(value / max(1, attempts[key]), 4) for key, value in successes.items()
        },
        successes=successes,
        attempts=attempts,
    )


def simulate_bandit(
    *,
    seed: int = 7,
    tasks_per_type: int = 333,
    success_rates: dict[str, float] | None = None,
) -> SimulationReport:
    rates = success_rates or {
        "mock/weak": 0.3,
        "mock/mid": 0.6,
        "mock/strong": 0.9,
    }
    return _simulate(
        seed=seed,
        tasks_per_type=tasks_per_type,
        success_rates=rates,
        policies=("bandit", "round_robin", "fixed_order"),
    )


def compare_policies(
    *,
    seed: int = 7,
    tasks: int = 1000,
    success_rates: dict[str, float] | None = None,
) -> SimulationReport:
    rates = success_rates or {
        "mock/weak": 0.3,
        "mock/mid": 0.6,
        "mock/strong": 0.9,
    }
    return _simulate(
        seed=seed,
        tasks_per_type=max(1, tasks // len(TASK_TYPES)),
        success_rates=rates,
        policies=("bandit", "round_robin", "fixed_order", "greedy_posterior"),
    )


def write_report(report: SimulationReport | dict[str, Any], path: str | Path) -> Path:
    payload = report.as_dict() if isinstance(report, SimulationReport) else report
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(payload, sort_keys=True, indent=2), encoding="utf-8")
    return target
