"""Estimate tokens and seconds per planned step.

Every value produced here is an estimate. Estimates combine a task-type
heuristic, the size of files attached to the task, and observed history. The
safety multiplier shrinks towards ``1.0`` as history for a step type grows, so
cold-start plans are deliberately pessimistic.
"""

from __future__ import annotations

import math
import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from statistics import median

STEP_TYPES = {
    "inspect",
    "edit",
    "test",
    "fix",
    "docs",
    "refactor",
    "research",
    "verify",
    "general",
}

RISK_LEVELS = {"low", "medium", "high"}


@dataclass(frozen=True)
class StepObservation:
    """One historical step used to calibrate estimates."""

    task_type: str
    model: str
    step_type: str
    tokens: int
    seconds: float
    success: bool = True


@dataclass(frozen=True)
class StepEstimate:
    """A p50/p90 estimate for one step. ``is_estimate`` is always true."""

    id: str
    type: str
    title: str
    tokens_p50: int
    tokens_p90: int
    seconds_p50: float
    seconds_p90: float
    risk: str
    basis: str
    samples: int
    confidence: str
    is_estimate: bool = True

    def as_dict(self) -> dict[str, object]:
        return {
            "id": self.id,
            "type": self.type,
            "title": self.title,
            "tokens_p50": self.tokens_p50,
            "tokens_p90": self.tokens_p90,
            "seconds_p50": self.seconds_p50,
            "seconds_p90": self.seconds_p90,
            "risk": self.risk,
            "basis": self.basis,
            "samples": self.samples,
            "confidence": self.confidence,
            "is_estimate": self.is_estimate,
        }


@dataclass(frozen=True)
class _Profile:
    type: str
    title: str
    tokens: int
    risk: str


# Heuristic step templates by task type. Keys are the classifier task types plus
# a deterministic keyword fallback so estimation works without a model.
_TEMPLATES: dict[str, tuple[_Profile, ...]] = {
    "debug": (
        _Profile("inspect", "Reproduce and locate the failure", 900, "low"),
        _Profile("fix", "Patch the root cause", 1200, "medium"),
        _Profile("test", "Run the affected tests", 700, "low"),
        _Profile("verify", "Verify the full check set", 500, "low"),
    ),
    "test_fix": (
        _Profile("inspect", "Read the failing test and trace", 800, "low"),
        _Profile("fix", "Fix the regression", 1100, "medium"),
        _Profile("test", "Re-run the failing tests", 600, "low"),
        _Profile("verify", "Verify the suite", 500, "low"),
    ),
    "tests": (
        _Profile("inspect", "Inspect the target module", 700, "low"),
        _Profile("edit", "Write the tests", 1400, "low"),
        _Profile("test", "Run the new tests", 900, "low"),
    ),
    "refactor": (
        _Profile("inspect", "Map the code to change", 800, "low"),
        _Profile("refactor", "Refactor the module", 1500, "medium"),
        _Profile("test", "Run the suite", 800, "low"),
    ),
    "boilerplate": (
        _Profile("edit", "Scaffold the package", 1200, "low"),
        _Profile("test", "Smoke-test the scaffold", 500, "low"),
    ),
    "docs": (
        _Profile("inspect", "Gather the facts", 600, "low"),
        _Profile("docs", "Write the documentation", 1300, "low"),
        _Profile("verify", "Check the examples", 400, "low"),
    ),
    "documentation": (
        _Profile("inspect", "Gather the facts", 600, "low"),
        _Profile("docs", "Write the documentation", 1300, "low"),
        _Profile("verify", "Check the examples", 400, "low"),
    ),
    "architecture": (
        _Profile("research", "Review constraints and prior art", 900, "low"),
        _Profile("edit", "Write the design", 1400, "medium"),
        _Profile("verify", "Review for consistency", 500, "low"),
    ),
    "ui": (
        _Profile("inspect", "Inspect components and styles", 700, "low"),
        _Profile("edit", "Implement the UI change", 1300, "medium"),
        _Profile("test", "Run the UI tests", 700, "low"),
    ),
    "devops": (
        _Profile("inspect", "Read the pipeline and logs", 700, "low"),
        _Profile("edit", "Update the workflow", 1100, "medium"),
        _Profile("verify", "Validate the pipeline", 600, "low"),
    ),
    "data": (
        _Profile("inspect", "Profile the data source", 700, "low"),
        _Profile("edit", "Implement the transform", 1200, "medium"),
        _Profile("verify", "Validate counts and schema", 600, "low"),
    ),
    "code_edit": (
        _Profile("inspect", "Inspect the target code", 700, "low"),
        _Profile("edit", "Make the focused edit", 1100, "medium"),
        _Profile("test", "Run the relevant tests", 600, "low"),
    ),
    "analysis": (
        _Profile("inspect", "Collect evidence", 800, "low"),
        _Profile("research", "Analyse the evidence", 1000, "low"),
        _Profile("verify", "Summarise findings", 500, "low"),
    ),
    "planning": (
        _Profile("research", "Gather constraints", 700, "low"),
        _Profile("edit", "Write the plan", 1100, "low"),
    ),
    "other": (
        _Profile("inspect", "Inspect the task and files", 700, "low"),
        _Profile("edit", "Implement the change", 1200, "medium"),
        _Profile("test", "Run the relevant tests", 700, "low"),
        _Profile("verify", "Verify the result", 500, "low"),
    ),
    "unknown": (
        _Profile("inspect", "Inspect the task and files", 700, "low"),
        _Profile("edit", "Implement the change", 1200, "medium"),
        _Profile("test", "Run the relevant tests", 700, "low"),
        _Profile("verify", "Verify the result", 500, "low"),
    ),
}

_TASK_KEYWORDS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "test_fix",
        re.compile(r"\b(failing test|test failure|fix the test|pytest|traceback)\b", re.I),
    ),
    ("tests", re.compile(r"\b(unit tests?|add tests?|write tests?|test suite)\b", re.I)),
    ("debug", re.compile(r"\b(debug|crash|stack trace|null pointer|regression)\b", re.I)),
    ("refactor", re.compile(r"\b(refactor|simplify|extract|clean up|duplicate)\b", re.I)),
    ("docs", re.compile(r"\b(docs?|readme|documentation|explain|summari[sz]e)\b", re.I)),
    ("architecture", re.compile(r"\b(architecture|design|adr|system design|roadmap)\b", re.I)),
    ("ui", re.compile(r"\b(ui|react|component|button|accessibility|css|layout)\b", re.I)),
    (
        "devops",
        re.compile(r"\b(devops|docker|github actions|workflow|deploy|terraform|ci)\b", re.I),
    ),
    ("data", re.compile(r"\b(csv|json|sql|sqlite|dataset|parse|etl|dataframe)\b", re.I)),
    ("boilerplate", re.compile(r"\b(boilerplate|scaffold|stub|skeleton|template)\b", re.I)),
)


def infer_task_type(task_text: str) -> str:
    """Best-effort task type from keywords; deterministic and model-free."""

    for task_type, pattern in _TASK_KEYWORDS:
        if pattern.search(task_text):
            return task_type
    return "code_edit"


def _normalise_type(value: str) -> str:
    lowered = value.strip().lower()
    aliases = {
        "test_fix": "fix",
        "tests": "test",
        "documentation": "docs",
        "code_edit": "edit",
        "analysis": "research",
        "planning": "research",
        "unknown": "general",
        "other": "general",
    }
    mapped = aliases.get(lowered, lowered)
    return mapped if mapped in STEP_TYPES else "general"


def _files_tokens(files: Sequence[tuple[str, int]] | Sequence[tuple[str, float]]) -> int:
    total = 0
    for _name, size in files:
        try:
            bytes_value = max(0.0, float(size))
        except (TypeError, ValueError):
            continue
        total += int(bytes_value / 4)
    return total


def _history_stats(
    history: Iterable[StepObservation],
    task_type: str,
    step_type: str,
    model: str | None,
) -> tuple[float | None, float | None, int]:
    rows = [
        row
        for row in history
        if row.task_type == task_type
        and _normalise_type(row.step_type) == step_type
        and (model is None or row.model == model)
    ]
    if not rows:
        # Fall back to any model for this task and step type.
        rows = [
            row
            for row in history
            if row.task_type == task_type and _normalise_type(row.step_type) == step_type
        ]
    if not rows:
        return None, None, 0
    tokens = [max(0, row.tokens) for row in rows if row.tokens > 0]
    seconds = [max(0.0, row.seconds) for row in rows if row.seconds > 0]
    return (
        float(median(tokens)) if tokens else None,
        float(median(seconds)) if seconds else None,
        len(rows),
    )


def _shrink(base: float, samples: int, floor: float) -> float:
    """A multiplier that moves from ``base`` towards ``floor`` as samples grow."""

    if base <= floor:
        return base
    return floor + (base - floor) / (1.0 + math.sqrt(max(0, samples)))


def _confidence(samples: int, basis: str) -> str:
    if basis == "history" and samples >= 10:
        return "high"
    if basis == "history" and samples >= 3:
        return "medium"
    return "low"


def estimate_steps(
    task_text: str,
    *,
    task_type: str | None = None,
    files: Sequence[tuple[str, int]] | Sequence[tuple[str, float]] = (),
    history: Iterable[StepObservation] = (),
    model: str | None = None,
    max_steps: int = 6,
    safety_multiplier: float = 1.5,
    tokens_per_file_kib: float = 8.0,
    base_step_seconds: float = 30.0,
    seconds_per_1k_tokens: float = 6.0,
    p90_spread: float = 1.6,
) -> list[StepEstimate]:
    """Return p50/p90 token and second estimates for each planned step."""

    resolved_type = (task_type or infer_task_type(task_text)).strip().lower()
    template = _TEMPLATES.get(resolved_type, _TEMPLATES["unknown"])
    observations = list(history)
    file_tokens = _files_tokens(files)
    extra_per_step = file_tokens // max(1, len(template))

    estimates: list[StepEstimate] = []
    for index, profile in enumerate(template[: max(1, max_steps)], start=1):
        hist_tokens, hist_seconds, samples = _history_stats(
            observations, resolved_type, profile.type, model
        )
        if hist_tokens is not None or hist_seconds is not None:
            base_tokens = hist_tokens if hist_tokens is not None else profile.tokens
            base_seconds = (
                hist_seconds
                if hist_seconds is not None
                else base_step_seconds + base_tokens / 1000.0 * seconds_per_1k_tokens
            )
            basis = "history"
        else:
            base_tokens = float(profile.tokens + extra_per_step)
            base_seconds = base_step_seconds + base_tokens / 1000.0 * seconds_per_1k_tokens
            basis = "heuristic"

        safety = _shrink(max(1.0, safety_multiplier), samples, 1.05)
        spread = _shrink(max(1.0, p90_spread), samples, 1.15)
        tokens_p50 = max(1, int(round(base_tokens * safety)))
        seconds_p50 = max(1.0, round(base_seconds * safety, 2))
        tokens_p90 = max(tokens_p50, int(round(tokens_p50 * spread)))
        seconds_p90 = max(seconds_p50, round(seconds_p50 * spread, 2))
        risk = profile.risk
        if tokens_p50 > 2500 and risk == "low":
            risk = "medium"
        estimates.append(
            StepEstimate(
                id=f"step-{index}",
                type=profile.type,
                title=profile.title,
                tokens_p50=tokens_p50,
                tokens_p90=tokens_p90,
                seconds_p50=seconds_p50,
                seconds_p90=seconds_p90,
                risk=risk,
                basis=basis,
                samples=samples,
                confidence=_confidence(samples, basis),
            )
        )
    return estimates


def safety_multiplier_for(samples: int, *, base: float = 1.5) -> float:
    """Expose the shrink curve for tests and documentation."""

    return _shrink(max(1.0, base), max(0, samples), 1.05)
