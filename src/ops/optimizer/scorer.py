"""Intelligent Model Scoring Engine - Phase 5.

Transparent scoring system that evaluates eligible models using configurable
weighted dimensions. Hard requirements (capability mismatches) are never
overridden by high scores. Missing metadata is treated as unknown, not
as a positive signal.
"""

from __future__ import annotations

from dataclasses import dataclass

from ops.optimizer.classifier import TaskClassification
from ops.optimizer.matcher import CapabilityMatch
from ops.providers.base import ModelInfo


@dataclass(frozen=True)
class ScoreComponents:
    """Individual scoring components."""

    task_suitability: float  # 0.0 - 1.0
    capability_match: float  # 0.0 - 1.0
    expected_quality: float  # 0.0 - 1.0
    reliability: float  # 0.0 - 1.0
    context_compatibility: float  # 0.0 - 1.0
    tool_compatibility: float  # 0.0 - 1.0
    latency_score: float  # 0.0 - 1.0 (1.0 = fastest)
    cost_score: float  # 0.0 - 1.0 (1.0 = cheapest)
    quota_score: float  # 0.0 - 1.0 (1.0 = most available)
    preference_score: float  # 0.0 - 1.0 (1.0 = most preferred)
    unknown_penalty: float  # 0.0 - 1.0, penalty for unknown metadata


@dataclass(frozen=True)
class ModelScore:
    """Complete scoring result for a model."""

    model_id: str
    provider: str
    total_score: float  # 0.0 - 1.0
    components: ScoreComponents
    hard_requirements_met: bool
    explanation: str

    def as_dict(self) -> dict[str, object]:
        return {
            "model_id": self.model_id,
            "provider": self.provider,
            "total_score": round(self.total_score, 4),
            "components": {
                "task_suitability": round(self.components.task_suitability, 4),
                "capability_match": round(self.components.capability_match, 4),
                "expected_quality": round(self.components.expected_quality, 4),
                "reliability": round(self.components.reliability, 4),
                "context_compatibility": round(self.components.context_compatibility, 4),
                "tool_compatibility": round(self.components.tool_compatibility, 4),
                "latency_score": round(self.components.latency_score, 4),
                "cost_score": round(self.components.cost_score, 4),
                "quota_score": round(self.components.quota_score, 4),
                "preference_score": round(self.components.preference_score, 4),
                "unknown_penalty": round(self.components.unknown_penalty, 4),
            },
            "hard_requirements_met": self.hard_requirements_met,
            "explanation": self.explanation,
        }


def _normalize(value: float, vmin: float, vmax: float) -> float:
    """Normalize value to 0.0-1.0 range."""
    if vmax <= vmin:
        return 0.5
    return max(0.0, min(1.0, (value - vmin) / (vmax - vmin)))


def score_model(
    match: CapabilityMatch,
    model: ModelInfo,
    classification: TaskClassification,
    weights: dict[str, float] | None = None,
    quota_score: float = 1.0,
    preference_score: float = 0.0,
) -> ModelScore:
    """Score a single model for a classified task.

    Args:
        match: Result from match_model_to_task
        model: ModelInfo for the model
        classification: TaskClassification for the task
        weights: Optional weight overrides for scoring dimensions
        quota_score: Quota availability score (0.0 - 1.0, 1.0 = plenty available)
        preference_score: User preference score (0.0 - 1.0)

    Returns:
        ModelScore with detailed breakdown and explanation
    """
    # Default weights - sum to 1.0
    default_weights = {
        "task_suitability": 0.20,
        "capability_match": 0.20,
        "expected_quality": 0.15,
        "reliability": 0.10,
        "context_compatibility": 0.10,
        "tool_compatibility": 0.05,
        "latency": 0.10,
        "cost": 0.05,
        "quota": 0.05,
        "preference": 0.05,
    }
    weights = weights or default_weights

    # Task suitability: how well the task category matches the model's strengths
    task_suitability = _compute_task_suitability(classification, model)

    # Capability match from the matcher
    capability_match = match.match_score

    # Expected quality: use model's quality score if available
    expected_quality = model.quality if model.quality is not None else 0.5

    # Reliability: based on provider stability (placeholder - all equal for now)
    reliability = 0.8  # Default moderate reliability

    # Context compatibility: how well the model's context fits the task
    context_compatibility = max(0.0, 1.0 - match.context_utilization) if match.context_fits else 0.0

    # Tool compatibility
    tool_compatibility = 1.0 if not classification.tool_requirement or model.tools else 0.0

    # Latency score: lower latency = higher score
    latency_score = 1.0 - min(1.0, model.latency_ms / 10000.0) if model.latency_ms else 0.5

    # Cost score: lower cost = higher score; unknown pricing = neutral
    if model.price_in is not None and model.price_out is not None:
        cost_score = 1.0 - min(
            1.0, (model.price_in + model.price_out) / 0.10
        )  # $0.10 per 1K tokens ref
    else:
        cost_score = 0.5  # Unknown pricing = neutral

    # Quota score
    quota_score_final = quota_score

    # Preference score
    preference_score_final = preference_score

    # Unknown penalty: penalize models with lots of unknown attributes
    unknown_count = 0
    total_attrs = 5
    if model.context_window is None:
        unknown_count += 1
    if model.price_in is None or model.price_out is None:
        unknown_count += 1
    unknown_penalty = unknown_count / total_attrs

    # Compute weighted total
    total = (
        weights["task_suitability"] * task_suitability
        + weights["capability_match"] * capability_match
        + weights["expected_quality"] * expected_quality
        + weights["reliability"] * reliability
        + weights["context_compatibility"] * context_compatibility
        + weights["tool_compatibility"] * tool_compatibility
        + weights["latency"] * latency_score
        + weights["cost"] * cost_score
        + weights["quota"] * quota_score_final
        + weights["preference"] * preference_score_final
        - weights.get("unknown_penalty", 0.05) * unknown_penalty
    )
    total = max(0.0, min(1.0, total))

    # Build explanation
    explanation_parts = []
    if not match.eligible:
        explanation_parts.append(f"Excluded: {', '.join(match.exclusion_reasons)}")
    else:
        top_components = sorted(
            [
                ("task_suitability", task_suitability),
                ("capability_match", capability_match),
                ("expected_quality", expected_quality),
                ("context", context_compatibility),
                ("latency", latency_score),
                ("cost", cost_score),
            ],
            key=lambda x: -x[1],
        )[:3]
        top_names = ", ".join(name for name, _ in top_components)
        explanation_parts.append(f"Selected for {top_names}")
        if unknown_penalty > 0.3:
            explanation_parts.append("Note: some model attributes unknown")

    hard_requirements_met = match.eligible

    return ModelScore(
        model_id=model.id,
        provider=model.provider,
        total_score=total,
        components=ScoreComponents(
            task_suitability=task_suitability,
            capability_match=capability_match,
            expected_quality=expected_quality,
            reliability=reliability,
            context_compatibility=context_compatibility,
            tool_compatibility=tool_compatibility,
            latency_score=latency_score,
            cost_score=cost_score,
            quota_score=quota_score_final,
            preference_score=preference_score_final,
            unknown_penalty=unknown_penalty,
        ),
        hard_requirements_met=hard_requirements_met,
        explanation="; ".join(explanation_parts) or "Selected based on overall score",
    )


def _compute_task_suitability(classification: TaskClassification, model: ModelInfo) -> float:
    """Compute how well the task category matches the model's strengths."""
    score = 0.5  # Base neutrality

    # Coding tasks prefer models with tools
    if classification.category in {
        "general_coding",
        "complex_engineering",
        "debugging",
        "code_review",
    }:
        if model.tools:
            score += 0.3
        if model.context_window and model.context_window >= 8192:
            score += 0.2

    # Architecture and research prefer high context
    if classification.category in {"architecture", "repository_analysis", "long_context_analysis"}:
        if model.context_window and model.context_window >= 16384:
            score += 0.3

    # Simple questions don't need much
    if classification.category == "simple_question":
        score = 0.7  # Any model can do this

    return max(0.0, min(1.0, score))


def rank_models(
    matches: list[CapabilityMatch],
    models_by_id: dict[str, ModelInfo],
    classification: TaskClassification,
    weights: dict[str, float] | None = None,
    quota_scores: dict[str, float] | None = None,
    preference_scores: dict[str, float] | None = None,
) -> list[ModelScore]:
    """Score and rank all eligible models.

    Returns models sorted by total score descending, with ineligible models
    excluded (or scored 0).
    """
    scores = []
    for match in matches:
        model = models_by_id.get(match.model_id)
        if model is None:
            continue
        if not match.eligible:
            # Ineligible models get score 0
            scores.append(
                ModelScore(
                    model_id=match.model_id,
                    provider=match.provider,
                    total_score=0.0,
                    components=ScoreComponents(
                        task_suitability=0.0,
                        capability_match=0.0,
                        expected_quality=0.0,
                        reliability=0.0,
                        context_compatibility=0.0,
                        tool_compatibility=0.0,
                        latency_score=0.0,
                        cost_score=0.0,
                        quota_score=0.0,
                        preference_score=0.0,
                        unknown_penalty=1.0,
                    ),
                    hard_requirements_met=False,
                    explanation=f"Excluded: {', '.join(match.exclusion_reasons)}",
                )
            )
            continue

        quota_score = quota_scores.get(match.model_id, 1.0) if quota_scores else 1.0
        preference_score = preference_scores.get(match.model_id, 0.0) if preference_scores else 0.0

        score = score_model(
            match,
            model,
            classification,
            weights=weights,
            quota_score=quota_score,
            preference_score=preference_score,
        )
        scores.append(score)

    return sorted(scores, key=lambda s: -s.total_score)
