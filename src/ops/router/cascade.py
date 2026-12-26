from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import Any

from ops.config import RouterConfig
from ops.router.classifier import TaskType
from ops.router.policy import Candidate


class CascadeLevel(StrEnum):
    L0 = "L0"
    L1 = "L1"
    L2 = "L2"
    L3 = "L3"


@dataclass(frozen=True)
class CascadeStep:
    level: CascadeLevel
    candidates: tuple[Candidate, ...]
    reason: str

    def as_dict(self) -> dict[str, Any]:
        return {
            "level": self.level.value,
            "candidates": [item.model for item in self.candidates],
            "reason": self.reason,
        }


@dataclass(frozen=True)
class CascadePlan:
    steps: tuple[CascadeStep, ...]
    candidates: tuple[Candidate, ...]
    reason: str

    def as_dict(self) -> dict[str, Any]:
        return {
            "steps": [step.as_dict() for step in self.steps],
            "candidates": [item.model for item in self.candidates],
            "reason": self.reason,
        }


def _tier(candidate: Candidate) -> CascadeLevel:
    info = candidate.info
    if info is None:
        return CascadeLevel.L1
    if not info.free:
        return CascadeLevel.L3
    local = info.provider in {"mock", "ollama"}
    if local or info.quality <= 0.6:
        return CascadeLevel.L0
    if info.quality <= 0.8:
        return CascadeLevel.L1
    return CascadeLevel.L2


def plan_cascade(
    task_type: TaskType | str,
    candidates: list[Candidate],
    config: RouterConfig,
    *,
    allow_paid: bool = False,
) -> CascadePlan:
    label = task_type.value if isinstance(task_type, TaskType) else str(task_type)
    ordered = sorted(candidates, key=lambda item: -item.score)
    tiers = {level: [item for item in ordered if _tier(item) == level] for level in CascadeLevel}
    if not allow_paid:
        tiers[CascadeLevel.L3] = []
    levels = (
        [CascadeLevel.L0, CascadeLevel.L1, CascadeLevel.L2]
        if label in config.l0_step_types
        else [CascadeLevel.L1, CascadeLevel.L2]
    )
    levels.append(CascadeLevel.L3)
    steps: list[CascadeStep] = []
    for level in levels:
        tier_candidates = tiers.get(level, [])
        if not tier_candidates:
            continue
        reason = f"{level.value} pool: {len(tier_candidates)} eligible model(s)"
        if level == CascadeLevel.L0:
            reason = f"L0 first for {label}; {len(tier_candidates)} local/small model(s)"
        if level == CascadeLevel.L3:
            reason = "L3 requires explicit paid consent"
        steps.append(CascadeStep(level, tuple(tier_candidates), reason))
    if not steps:
        steps.append(CascadeStep(CascadeLevel.L1, tuple(ordered), "cascade fallback"))
    flattened: list[Candidate] = []
    seen: set[str] = set()
    for step in steps:
        for candidate in step.candidates:
            if candidate.model in seen:
                continue
            seen.add(candidate.model)
            flattened.append(candidate)
    return CascadePlan(
        tuple(steps), tuple(flattened), " -> ".join(step.level.value for step in steps)
    )


def escalation_reason(
    *,
    failures: int,
    parse_failures: int,
    low_success: bool,
    empty_output: bool,
    config: RouterConfig,
) -> str | None:
    if failures >= config.max_failures:
        return f"verifier failed {failures} time(s)"
    if parse_failures >= config.max_failures:
        return f"tool output parse failed {parse_failures} time(s)"
    if low_success:
        return f"predicted success below {config.low_success_cutoff:.2f}"
    if empty_output:
        return "empty or garbled output"
    return None
