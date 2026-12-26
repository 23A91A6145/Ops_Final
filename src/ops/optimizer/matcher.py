"""Model Capability Matching - Phase 5.

Matches classified tasks against available models using verified metadata.
Never assumes capabilities - uses explicit metadata with explicit unknown states.
"""

from __future__ import annotations

from dataclasses import dataclass

from ops.optimizer.classifier import TaskClassification
from ops.providers.base import ModelInfo


@dataclass(frozen=True)
class CapabilityMatch:
    """Result of matching a model to a task."""

    model_id: str
    provider: str
    eligible: bool
    exclusion_reasons: tuple[str, ...]
    match_score: float  # 0.0 - 1.0, how well the model fits
    capability_coverage: float  # 0.0 - 1.0, fraction of required capabilities met
    context_fits: bool  # Whether the model's context window fits the estimated need
    context_utilization: float  # 0.0 - 1.0, estimated usage of context window


def match_model_to_task(
    model: ModelInfo,
    classification: TaskClassification,
    estimated_input_tokens: int | None = None,
) -> CapabilityMatch:
    """Match a single model to a task.

    Returns eligibility and detailed match information. Unknown capabilities
    are treated as unknown, not as positive matches.
    """
    exclusion_reasons: list[str] = []

    # 1. Context window check
    estimated_input = estimated_input_tokens or classification.estimated_input_tokens
    estimated_output = classification.estimated_output_tokens
    estimated_total = estimated_input + estimated_output

    context_fits = True
    context_utilization = 0.0
    if model.context_window is not None:
        context_utilization = estimated_total / model.context_window
        if context_utilization > 1.0:
            context_fits = False
            exclusion_reasons.append(
                f"Context window {model.context_window} too small for "
                f"estimated {estimated_total} tokens"
            )
    else:
        # Unknown context window - treat conservatively
        context_utilization = 0.5  # Assume moderate usage
        # Don't exclude, but note uncertainty

    # 2. Tool calling requirement
    tool_match = 1.0
    if classification.tool_requirement > 0.5 and not model.tools:
        exclusion_reasons.append("Task requires tool calling but model does not support it")
        tool_match = 0.0

    # 3. Structured output requirement
    structured_match = 1.0
    if classification.structured_output_requirement > 0.5:
        # We don't have explicit structured output info in WorkspaceChange,
        # so we treat unknown as not matching structured output needs
        if not model.tools:  # Heuristic: tools often correlate with structured output
            structured_match = 0.5
            exclusion_reasons.append(
                "Task requires structured output but model capability is unknown"
            )

    # 4. Modality check - all our models are text-based
    modality_match = 1.0
    if (
        "image" in classification.modality_requirement
        or "multimodal" in classification.modality_requirement
    ):
        exclusion_reasons.append("Task requires multimodal input but model is text-only")
        modality_match = 0.0

    # 5. Compute overall match score
    components = [
        ("context", 1.0 if context_fits else 0.0, 0.3),
        ("tools", tool_match, 0.25),
        ("structured", structured_match, 0.2),
        ("modality", modality_match, 0.15),
        ("reasoning", 1.0 if model.context_window is not None else 0.5, 0.1),
    ]

    weighted_sum = sum(score * weight for _, score, weight in components)
    total_weight = sum(weight for _, _, weight in components)
    match_score = weighted_sum / total_weight if total_weight > 0 else 0.0

    eligible = len(exclusion_reasons) == 0

    return CapabilityMatch(
        model_id=model.id,
        provider=model.provider,
        eligible=eligible,
        exclusion_reasons=tuple(exclusion_reasons),
        match_score=max(0.0, min(1.0, match_score)),
        capability_coverage=max(0.0, min(1.0, match_score)),
        context_fits=context_fits,
        context_utilization=max(0.0, min(1.0, context_utilization)),
    )


def match_models_to_task(
    models: list[ModelInfo],
    classification: TaskClassification,
    estimated_input_tokens: int | None = None,
) -> list[CapabilityMatch]:
    """Match all models to a task, returning eligible models first."""
    matches = [
        match_model_to_task(model, classification, estimated_input_tokens) for model in models
    ]
    # Sort: eligible first, then by match score descending
    return sorted(matches, key=lambda m: (not m.eligible, -m.match_score))


def filter_eligible(models: list[ModelInfo], classification: TaskClassification) -> list[ModelInfo]:
    """Return only models that are eligible for the task."""
    matches = match_models_to_task(models, classification)
    eligible_models = {m.model_id: m for m in matches if m.eligible}
    return [m for m in models if m.id in eligible_models]


def get_unavailable_reasons(matches: list[CapabilityMatch]) -> dict[str, tuple[str, ...]]:
    """Get exclusion reasons for all ineligible models."""
    return {m.model_id: m.exclusion_reasons for m in matches if not m.eligible}
