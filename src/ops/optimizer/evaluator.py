"""Evaluation Engine - Phase 5.

Provides reproducible, deterministic evaluation of model performance on
coding-related tasks. Live evaluations require explicit user-provided
credentials and are disabled by default.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum
from typing import Any

BENCHMARK_VERSION = "benchmarks-v1"


class EvalTaskType(StrEnum):
    CODE_GENERATION = "code_generation"
    DEBUGGING = "debugging"
    CODE_REVIEW = "code_review"
    TEST_GENERATION = "test_generation"
    ARCHITECTURE = "architecture"
    REPOSITORY_UNDERSTANDING = "repository_understanding"
    DOCUMENTATION = "documentation"


@dataclass(frozen=True)
class EvalCase:
    """A single evaluation case."""

    task_id: str
    task_type: EvalTaskType
    prompt: str
    expected_output: str | None = None
    test_commands: tuple[str, ...] = ()
    expected_tool_calls: tuple[str, ...] = ()
    max_tokens: int = 512
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class EvalResult:
    """Result of evaluating a single model on a single case."""

    task_id: str
    model_id: str
    provider: str
    success: bool
    correctness_score: float  # 0.0 - 1.0
    tool_success: bool  # Whether tool calls succeeded (if applicable)
    latency_ms: float
    cost_usd: float | None
    error_message: str | None
    output_hash: str | None  # SHA-256 of output, not the output itself

    def as_dict(self) -> dict[str, Any]:
        return {
            "task_id": self.task_id,
            "model_id": self.model_id,
            "provider": self.provider,
            "success": self.success,
            "correctness_score": self.correctness_score,
            "tool_success": self.tool_success,
            "latency_ms": self.latency_ms,
            "cost_usd": self.cost_usd,
            "error_message": self.error_message,
            "output_hash": self.output_hash,
        }


@dataclass(frozen=True)
class EvaluationResult:
    """Result of evaluating models on a set of tasks."""

    eval_id: str
    task_type: EvalTaskType
    results: tuple[EvalResult, ...]
    summary: dict[str, Any]
    created_at: str
    live: bool  # False = synthetic/mock, True = live with real credentials
    benchmark_version: str = BENCHMARK_VERSION

    def as_dict(self) -> dict[str, Any]:
        return {
            "eval_id": self.eval_id,
            "task_type": self.task_type.value,
            "benchmark_version": self.benchmark_version,
            "results": [r.as_dict() for r in self.results],
            "summary": self.summary,
            "created_at": self.created_at,
            "live": self.live,
        }


class EvaluationEngine:
    """Deterministic evaluation engine for model comparison.

    Uses mock/synthetic evaluations by default. Live evaluations require
    explicit user-provided credentials.
    """

    def __init__(self, models: list[dict[str, Any]]) -> None:
        """Initialize with available models.

        Args:
            models: List of dicts with keys: id, provider, quality, latency_ms
        """
        self.models = models

    def evaluate(
        self,
        task_type: EvalTaskType,
        cases: list[EvalCase],
        model_ids: list[str] | None = None,
        *,
        live: bool = False,
        credentials: dict[str, str] | None = None,
        eval_id: str | None = None,
    ) -> EvaluationResult:
        """Run an evaluation.

        Args:
            task_type: Type of task being evaluated
            cases: List of evaluation cases
            model_ids: Models to evaluate (None = all available)
            live: Whether to use live provider calls (requires credentials)
            credentials: User-provided credentials for live evaluation

        Returns:
            EvaluationResult with deterministic/mock results unless live=True
            with credentials provided
        """
        if live and not credentials:
            raise ValueError("Live evaluation requires user-provided credentials")

        models_to_eval = model_ids or [m["id"] for m in self.models]

        results: list[EvalResult] = []
        for model_id in models_to_eval:
            model_info = next((m for m in self.models if m["id"] == model_id), None)
            if not model_info:
                continue

            for case in cases:
                result = self._evaluate_single(model_info, case, live=live, credentials=credentials)
                results.append(result)

        summary = self._compute_summary(results)

        case_digest = "|".join(case.task_id for case in cases)
        model_digest = "|".join(models_to_eval)
        digest = hashlib.sha256(
            f"{task_type.value}|{case_digest}|{model_digest}".encode()
        ).hexdigest()[:12]

        return EvaluationResult(
            eval_id=eval_id or f"eval_{task_type.value}_{digest}",
            task_type=task_type,
            results=tuple(results),
            summary=summary,
            created_at=datetime.now(UTC).isoformat(),
            live=live,
            benchmark_version=BENCHMARK_VERSION,
        )

    def _evaluate_single(
        self,
        model: dict[str, Any],
        case: EvalCase,
        *,
        live: bool,
        credentials: dict[str, str] | None,
    ) -> EvalResult:
        """Evaluate a single model on a single case."""
        if live:
            # Live evaluation would call the provider API here
            # Requires credentials - for now return a placeholder
            return EvalResult(
                task_id=case.task_id,
                model_id=model["id"],
                provider=model["provider"],
                success=False,
                correctness_score=0.0,
                tool_success=False,
                latency_ms=0.0,
                cost_usd=None,
                error_message="Live evaluation requires explicit credentials and implementation",
                output_hash=None,
            )

        # Deterministic mock evaluation
        quality = model.get("quality", 0.5)
        latency_ms = model.get("latency_ms", 100.0)
        cost_usd = (
            model.get("price_in", 0.0) * (case.max_tokens / 1000.0)
            if model.get("price_in")
            else None
        )

        # Deterministic success based on quality
        digest = hashlib.sha256(f"{model['id']}:{case.task_id}".encode()).hexdigest()
        hash_val = int(digest[:8], 16) / 0xFFFFFFFF
        success = hash_val < quality
        correctness_score = quality if success else quality * 0.3
        tool_success = success and not case.expected_tool_calls  # Simplified

        return EvalResult(
            task_id=case.task_id,
            model_id=model["id"],
            provider=model["provider"],
            success=success,
            correctness_score=round(correctness_score, 4),
            tool_success=tool_success,
            latency_ms=latency_ms,
            cost_usd=cost_usd,
            error_message=None if success else "Mock evaluation failure",
            output_hash=hashlib.sha256(f"{model['id']}:{case.task_id}:output".encode()).hexdigest(),
        )

    def _compute_summary(self, results: list[EvalResult]) -> dict[str, Any]:
        """Compute summary statistics from results."""
        if not results:
            return {
                "total_cases": 0,
                "models_evaluated": 0,
                "avg_success_rate": 0.0,
                "avg_correctness": 0.0,
                "avg_latency_ms": 0.0,
                "total_cost_usd": None,
            }

        models = set(r.model_id for r in results)
        success_rates: dict[str, float] = {}
        correctness_scores: dict[str, float] = {}
        latencies: list[float] = []
        costs: list[float] = []

        for model_id in models:
            model_results = [r for r in results if r.model_id == model_id]
            if model_results:
                success_rates[model_id] = sum(1 for r in model_results if r.success) / len(
                    model_results
                )
                correctness_scores[model_id] = sum(
                    r.correctness_score for r in model_results
                ) / len(model_results)
                latencies.extend(r.latency_ms for r in model_results if r.latency_ms is not None)
                costs.extend(r.cost_usd for r in model_results if r.cost_usd is not None)

        return {
            "total_cases": len(results),
            "models_evaluated": len(models),
            "avg_success_rate": round(sum(success_rates.values()) / len(success_rates), 4)
            if success_rates
            else 0.0,
            "avg_correctness": round(sum(correctness_scores.values()) / len(correctness_scores), 4)
            if correctness_scores
            else 0.0,
            "avg_latency_ms": round(sum(latencies) / len(latencies), 2) if latencies else None,
            "total_cost_usd": round(sum(costs), 4) if costs else None,
            "best_model": max(success_rates, key=lambda k: success_rates[k])
            if success_rates
            else None,
        }


class BenchmarkSuite:
    """Pre-defined benchmark suites for common task types."""

    @staticmethod
    def coding_benchmark() -> list[EvalCase]:
        """Standard coding evaluation cases."""
        return [
            EvalCase(
                task_id="coding_fizzbuzz",
                task_type=EvalTaskType.CODE_GENERATION,
                prompt="Write a FizzBuzz program in Python that prints numbers 1-100.",
                expected_output="FizzBuzz",
                max_tokens=200,
            ),
            EvalCase(
                task_id="coding_sort",
                task_type=EvalTaskType.CODE_GENERATION,
                prompt="Write a Python function to sort a list of dictionaries by a given key.",
                max_tokens=300,
            ),
        ]

    @staticmethod
    def debugging_benchmark() -> list[EvalCase]:
        """Debugging evaluation cases."""
        return [
            EvalCase(
                task_id="debug_null_pointer",
                task_type=EvalTaskType.DEBUGGING,
                prompt=(
                    "Find and fix the bug: def foo(x): return x['key']  "
                    "# KeyError when x has no 'key'"
                ),
                max_tokens=200,
            ),
        ]

    @staticmethod
    def code_review_benchmark() -> list[EvalCase]:
        """Code review evaluation cases."""
        return [
            EvalCase(
                task_id="review_security",
                task_type=EvalTaskType.CODE_REVIEW,
                prompt=(
                    "Review this code for security issues: "
                    "def process(user_input): exec(user_input)"
                ),
                max_tokens=300,
            ),
        ]

    @staticmethod
    def all_benchmarks() -> list[EvalCase]:
        """All benchmark cases."""
        return (
            BenchmarkSuite.coding_benchmark()
            + BenchmarkSuite.debugging_benchmark()
            + BenchmarkSuite.code_review_benchmark()
        )
