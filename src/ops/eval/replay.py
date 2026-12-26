"""Seeded policy replay over the PART_11 outcome matrix."""

from __future__ import annotations

import hashlib
import json
import math
import random
from collections.abc import Iterable, Sequence
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, cast

from ops.eval.matrix import MatrixRecord

DAY_SECONDS = 86_400.0
MAX_ATTEMPTS = 3
POLICIES = (
    "best-single",
    "manual-switch",
    "fallback-on-429",
    "round-robin",
    "cheapest-first",
    "routellm-style",
    "ops-rules",
    "ops-bandit",
    "ops-cascade",
    "ops-handoff",
    "ops-full",
)


@dataclass(frozen=True)
class Attempt:
    passed: bool
    tokens: int
    latency_ms: float
    cost_usd: float
    error: str | None


@dataclass(frozen=True)
class TaskRun:
    task_id: str
    policy: str
    budget: int
    completed: bool
    attempts: int
    switches: int
    waiting_seconds: float
    elapsed_seconds: float
    cost_usd: float
    tokens: int
    last_error: str | None


@dataclass(frozen=True)
class ReplaySummary:
    policy: str
    budget: int
    tasks: int
    completed: int
    completion_rate: float
    tasks_per_100_requests: float
    mean_waiting_seconds: float
    mean_elapsed_seconds: float
    attempts: int
    switches: int
    cost_usd: float
    tokens: int

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


def _stable_int(*parts: object) -> int:
    material = "|".join(str(part) for part in parts).encode("utf-8")
    return int.from_bytes(hashlib.sha256(material).digest()[:8], "big")


def _index(records: Sequence[MatrixRecord]) -> dict[str, dict[str, list[Attempt]]]:
    result: dict[str, dict[str, list[Attempt]]] = {}
    for record in sorted(records, key=lambda item: (item.task_id, item.model, item.trial)):
        attempts = result.setdefault(record.task_id, {}).setdefault(record.model, [])
        attempts.append(
            Attempt(
                passed=record.passed,
                tokens=record.tokens,
                latency_ms=record.latency_ms,
                cost_usd=record.cost_usd,
                error=record.error,
            )
        )
    return result


def _model_rank(
    index: dict[str, dict[str, list[Attempt]]],
    calibration: set[str],
) -> tuple[dict[str, float], dict[str, float], dict[str, float], list[str]]:
    quality: dict[str, float] = {}
    latency: dict[str, float] = {}
    cost: dict[str, float] = {}
    models = sorted({model for task in index.values() for model in task})
    for model in models:
        attempts = [
            attempt
            for task_id, task in index.items()
            if task_id in calibration
            for attempt in task.get(model, [])
        ]
        total = len(attempts)
        successes = sum(1 for attempt in attempts if attempt.passed)
        quality[model] = (successes + 1.0) / (total + 2.0)
        latency[model] = (
            sum(attempt.latency_ms for attempt in attempts) / total if total else math.inf
        )
        cost[model] = sum(attempt.cost_usd for attempt in attempts) / total if total else 0.0
    ranked = sorted(models, key=lambda model: (-quality[model], latency[model], model))
    return quality, latency, cost, ranked


def _difficulty(task_id: str, suite_root: Path | None) -> str:
    if suite_root is not None:
        metadata = suite_root / task_id / "meta.json"
        if metadata.exists():
            return str(json.loads(metadata.read_text(encoding="utf-8")).get("difficulty", "medium"))
    return "medium"


def _calibration_tasks(task_ids: Iterable[str]) -> set[str]:
    return {task_id for task_id in task_ids if _stable_int("calibration", task_id) % 2 == 0}


class _Policy:
    def __init__(
        self,
        name: str,
        *,
        rank: list[str],
        quality: dict[str, float],
        latency: dict[str, float],
        cost: dict[str, float],
        difficulty: dict[str, str],
        seed: int,
    ) -> None:
        self.name = name
        self.rank = rank
        self.quality = quality
        self.latency = latency
        self.cost = cost
        self.difficulty = difficulty
        self.random = random.Random(_stable_int(seed, name))
        self.round = 0
        self.bandit = {
            model: [
                1.0 + 4.0 * quality.get(model, 0.5),
                1.0 + 4.0 * (1.0 - quality.get(model, 0.5)),
            ]
            for model in rank
        }
        self.last: dict[str, str] = {}

    def _best(self, candidates: Sequence[str]) -> str:
        return candidates[0] if candidates else self.rank[0]

    def _cheap(self) -> list[str]:
        return sorted(self.rank, key=lambda model: (self.cost[model], -self.quality[model]))

    def _strong(self) -> list[str]:
        return sorted(self.rank, key=lambda model: (-self.quality[model], self.latency[model]))

    def _bandit_choice(self, candidates: Sequence[str]) -> str:
        def sample(model: str) -> float:
            alpha, beta = self.bandit[model]
            return self.random.betavariate(alpha, beta)

        return max(candidates, key=sample)

    def _difficulty_candidates(self, task_id: str, attempt: int) -> list[str]:
        difficulty = self.difficulty.get(task_id, "medium")
        strong = self._strong()
        cheap = self._cheap()
        if difficulty == "hard":
            return strong[:2] if attempt == 1 else strong
        if difficulty == "easy":
            return cheap[:2] if attempt == 1 else strong
        return cheap[:1] + strong[:2]

    def choose(self, task_id: str, attempt: int, history: Sequence[tuple[str, Attempt]]) -> str:
        if self.name == "best-single":
            return self.rank[0]
        if self.name == "manual-switch":
            if not history:
                return self.rank[0]
            if history[-1][1].passed:
                return history[-1][0]
            used = {model for model, _ in history}
            for model in self._strong():
                if model not in used:
                    return model
            return self._best(self._strong())
        if self.name == "fallback-on-429":
            if not history:
                return self._cheap()[0]
            last_model, last_attempt = history[-1]
            if last_attempt.error and "rate" in last_attempt.error:
                ranked = self._cheap()
                position = ranked.index(last_model)
                return ranked[(position + 1) % len(ranked)]
            return last_model
        if self.name == "round-robin":
            model = self.rank[self.round % len(self.rank)]
            self.round += 1
            return model
        if self.name == "cheapest-first":
            if not history:
                return self._cheap()[0]
            used = {model for model, _ in history}
            for model in self._cheap():
                if model not in used:
                    return model
            return self._cheap()[0]
        if self.name == "routellm-style":
            candidates = self._difficulty_candidates(task_id, attempt)
            return self._best(candidates)
        if self.name == "ops-rules":
            return self._best(self._difficulty_candidates(task_id, attempt))
        if self.name == "ops-bandit":
            return self._bandit_choice(self._difficulty_candidates(task_id, attempt))
        if self.name == "ops-cascade":
            ladder = self._cheap()
            return ladder[min(attempt - 1, len(ladder) - 1)]
        if self.name == "ops-handoff":
            if not history or history[-1][1].passed:
                return self._best(self._difficulty_candidates(task_id, 1))
            return self._best(self._strong())
        if self.name == "ops-full":
            if attempt >= max(2, len(self.rank) - 1):
                return self._best(self._strong())
            candidates = self._difficulty_candidates(task_id, attempt)
            return self._bandit_choice(candidates)
        raise ValueError(f"unknown policy: {self.name}")

    def update(self, model: str, attempt: Attempt) -> None:
        if self.name in {"ops-bandit", "ops-full"}:
            alpha, beta = self.bandit[model]
            self.bandit[model] = [
                alpha + (1.0 if attempt.passed else 0.0),
                beta + (0.0 if attempt.passed else 1.0),
            ]


def _simulate_policy(
    policy: _Policy,
    tasks: Sequence[str],
    index: dict[str, dict[str, list[Attempt]]],
    *,
    budget: int,
    deadline_seconds: float,
) -> list[TaskRun]:
    slot = DAY_SECONDS / max(1, budget)
    day = 0
    used_today = 0
    clock = 0.0
    runs: list[TaskRun] = []
    arrivals = {
        task_id: position * (DAY_SECONDS / max(1, len(tasks)))
        for position, task_id in enumerate(tasks)
    }
    for task_id in tasks:
        arrival = arrivals[task_id]
        deadline = arrival + deadline_seconds
        current = max(clock, arrival)
        history: list[tuple[str, Attempt]] = []
        completed = False
        last_error = None
        for attempt_number in range(1, MAX_ATTEMPTS + 1):
            if used_today >= budget:
                day += 1
                used_today = 0
                current = max(current, day * DAY_SECONDS)
            if current > deadline:
                break
            model = policy.choose(task_id, attempt_number, history)
            attempts = index.get(task_id, {}).get(model, [])
            if not attempts:
                last_error = "missing-outcome"
                break
            attempt = attempts[(attempt_number - 1) % len(attempts)]
            history.append((model, attempt))
            policy.update(model, attempt)
            used_today += 1
            clock = current + slot
            current = clock
            last_error = attempt.error
            if attempt.passed:
                completed = True
                break
        runs.append(
            TaskRun(
                task_id=task_id,
                policy=policy.name,
                budget=budget,
                completed=completed,
                attempts=len(history),
                switches=sum(
                    1
                    for previous, current_item in zip(history, history[1:], strict=False)
                    if previous[0] != current_item[0]
                ),
                waiting_seconds=max(0.0, current - arrival - len(history) * slot),
                elapsed_seconds=max(0.0, current - arrival),
                cost_usd=sum(attempt.cost_usd for _, attempt in history),
                tokens=sum(attempt.tokens for _, attempt in history),
                last_error=last_error,
            )
        )
    return runs


def _summary(policy: str, budget: int, runs: Sequence[TaskRun]) -> ReplaySummary:
    attempts = sum(run.attempts for run in runs)
    completed = sum(1 for run in runs if run.completed)
    return ReplaySummary(
        policy=policy,
        budget=budget,
        tasks=len(runs),
        completed=completed,
        completion_rate=completed / max(1, len(runs)),
        tasks_per_100_requests=100.0 * completed / max(1, attempts),
        mean_waiting_seconds=sum(run.waiting_seconds for run in runs) / max(1, len(runs)),
        mean_elapsed_seconds=sum(run.elapsed_seconds for run in runs) / max(1, len(runs)),
        attempts=attempts,
        switches=sum(run.switches for run in runs),
        cost_usd=sum(run.cost_usd for run in runs),
        tokens=sum(run.tokens for run in runs),
    )


def run_replay(
    records: Sequence[MatrixRecord],
    *,
    budgets: Sequence[int] = (25, 50, 100, 200),
    deadline_hours: float = 6.0,
    seed: int = 20261202,
    suite_root: str | Path | None = None,
    policies: Sequence[str] = POLICIES,
) -> dict[str, Any]:
    index = _index(records)
    task_ids = sorted(index)
    calibration = _calibration_tasks(task_ids)
    quality, latency, cost, rank = _model_rank(index, calibration)
    root = Path(suite_root) if suite_root else None
    difficulty = {task_id: _difficulty(task_id, root) for task_id in task_ids}
    summaries: list[ReplaySummary] = []
    task_runs: list[TaskRun] = []
    for budget in budgets:
        for name in policies:
            policy = _Policy(
                name,
                rank=rank,
                quality=quality,
                latency=latency,
                cost=cost,
                difficulty=difficulty,
                seed=seed,
            )
            runs = _simulate_policy(
                policy,
                task_ids,
                index,
                budget=budget,
                deadline_seconds=deadline_hours * 3600.0,
            )
            summaries.append(_summary(name, budget, runs))
            task_runs.extend(runs)
    return {
        "suite_hash": records[0].suite_hash if records else "",
        "is_synthetic": all(record.is_synthetic for record in records),
        "seed": seed,
        "budgets": list(budgets),
        "deadline_hours": deadline_hours,
        "calibration_tasks": len(calibration),
        "models": rank,
        "model_quality": quality,
        "summaries": [summary.as_dict() for summary in summaries],
        "runs": [asdict(run) for run in task_runs],
    }


def save_replay(payload: dict[str, Any], path: str | Path) -> Path:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return target


def load_replay(path: str | Path) -> dict[str, Any]:
    return cast(dict[str, Any], json.loads(Path(path).read_text(encoding="utf-8")))


def summarize_pairs(
    payload: dict[str, Any], *, baseline: str = "best-single", treatment: str = "ops-full"
) -> list[dict[str, Any]]:
    runs = payload["runs"]
    rows = []
    for budget in payload["budgets"]:
        by_policy: dict[str, dict[str, bool]] = {}
        for run in runs:
            if int(run["budget"]) != int(budget):
                continue
            by_policy.setdefault(str(run["policy"]), {})[str(run["task_id"])] = bool(
                run["completed"]
            )
        if baseline not in by_policy or treatment not in by_policy:
            continue
        task_ids = sorted(set(by_policy[baseline]) & set(by_policy[treatment]))
        rows.append(
            {
                "budget": budget,
                "tasks": len(task_ids),
                "baseline": [by_policy[baseline][task_id] for task_id in task_ids],
                "treatment": [by_policy[treatment][task_id] for task_id in task_ids],
            }
        )
    return rows
