"""Intelligent Model Router - Phase 5.

Combines task classification, capability matching, scoring, quota-aware
routing, and intelligent fallback into a complete model selection system.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import Any

from ops.optimizer.classifier import TaskClassification, classify_task
from ops.optimizer.matcher import match_models_to_task
from ops.optimizer.scorer import ModelScore, score_model
from ops.providers.base import ModelInfo
from ops.quota.tracker import QuotaTracker


class RoutingPolicy(StrEnum):
    """Routing policy modes."""

    AUTO = "auto"
    MANUAL = "manual"
    BEST_QUALITY = "best_quality"
    BALANCED = "balanced"
    COST_EFFICIENT = "cost_efficient"
    LOW_LATENCY = "low_latency"
    CODING_SPECIALIST = "coding_specialist"
    LOCAL_PREFERENCE = "local_preference"
    PROVIDER_PREFERENCE = "provider_preference"
    BUDGET_RESTRICTED = "budget_restricted"


@dataclass(frozen=True)
class RouteDecision:
    """Result of a routing decision."""

    selected_model: str | None
    selected_provider: str | None
    selected_model_info: ModelInfo | None
    confidence: float  # 0.0 - 1.0
    classification: TaskClassification
    eligible_models: list[ModelScore]
    excluded_models: list[dict[str, object]]
    policy: RoutingPolicy
    fallback_used: bool
    fallback_reason: str | None
    estimated_cost: float | None
    estimated_latency_ms: float | None
    quota_info: dict[str, Any]
    decision_timestamp: str
    explanation: str

    def as_dict(self) -> dict[str, Any]:
        return {
            "selected_model": self.selected_model,
            "selected_provider": self.selected_provider,
            "confidence": self.confidence,
            "classification": self.classification.as_dict(),
            "eligible_models": [s.as_dict() for s in self.eligible_models],
            "excluded_models": self.excluded_models,
            "policy": self.policy.value,
            "fallback_used": self.fallback_used,
            "fallback_reason": self.fallback_reason,
            "estimated_cost": self.estimated_cost,
            "estimated_latency_ms": self.estimated_latency_ms,
            "quota_info": self.quota_info,
            "decision_timestamp": self.decision_timestamp,
            "explanation": self.explanation,
        }


@dataclass(frozen=True)
class RoutingContext:
    """Context for a routing decision."""

    task_description: str
    messages: list[dict[str, str]]
    tools: list[dict[str, Any]] | None = None
    expected_output_format: str | None = None
    modalities: tuple[str, ...] = ("text",)
    user_preferences: dict[str, object] | None = None
    estimated_input_tokens: int | None = None
    preferred_model: str | None = None
    policy: RoutingPolicy = RoutingPolicy.AUTO
    max_cost: float | None = None
    max_latency_ms: float | None = None
    allow_fallback: bool = True
    max_fallback_attempts: int = 3


class ModelRouter:
    """Intelligent model router that selects the best model for each task."""

    def __init__(
        self,
        models: list[ModelInfo],
        tracker: QuotaTracker | None = None,
        default_policy: RoutingPolicy = RoutingPolicy.AUTO,
        weights: dict[str, float] | None = None,
        reliability_scores: dict[str, float] | None = None,
    ) -> None:
        self.models_by_id: dict[str, ModelInfo] = {m.id: m for m in models}
        self.models = list(models)
        self.tracker = tracker
        self.default_policy = default_policy
        self.reliability_scores = dict(reliability_scores or {})
        self.weights = weights or {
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

    def route(self, context: RoutingContext) -> RouteDecision:
        """Route a task to the best available model.

        Applies the full pipeline:
        1. Classify the task
        2. Match models to task capabilities
        3. Score eligible models
        4. Apply routing policy
        5. Handle fallbacks if needed
        6. Return explainable decision
        """
        from datetime import UTC, datetime

        # Step 1: Classify the task
        classification = classify_task(
            task_description=context.task_description,
            tools=context.tools,
            expected_output_format=context.expected_output_format,
            modalities=context.modalities,
            user_preferences=context.user_preferences,
        )

        # Step 2: Match models to task
        matches = match_models_to_task(
            self.models, classification, estimated_input_tokens=context.estimated_input_tokens
        )
        eligible_matches = [m for m in matches if m.eligible]

        # Step 3: Apply routing policy
        policy = context.policy if context.policy != RoutingPolicy.AUTO else self.default_policy
        requested_policy = policy

        selected_model = None
        selected_provider = None
        selected_model_info = None
        fallback_used = False
        fallback_reason = None

        if policy == RoutingPolicy.MANUAL:
            # Manual selection - user chooses, but hard capability requirements still apply
            if context.preferred_model:
                preferred = context.preferred_model
                match = next((m for m in matches if m.model_id == preferred), None)
                selected_model_info = self.models_by_id.get(preferred)
                if selected_model_info is None or match is None:
                    fallback_used = True
                    fallback_reason = f"Requested model '{preferred}' not found"
                    policy = RoutingPolicy.AUTO
                elif not match.eligible:
                    reasons = ", ".join(match.exclusion_reasons) or "hard requirements not met"
                    fallback_used = True
                    fallback_reason = f"Requested model '{preferred}' is not eligible: {reasons}"
                    policy = RoutingPolicy.AUTO
                else:
                    selected_model = preferred
                    selected_provider = selected_model_info.provider
            else:
                fallback_used = True
                fallback_reason = "No preferred model specified for manual routing"
                policy = RoutingPolicy.AUTO

        if policy in {RoutingPolicy.AUTO, RoutingPolicy.BALANCED, RoutingPolicy.BEST_QUALITY}:
            # Score all eligible models and pick the best
            eligible_models = [
                score_model(
                    match,
                    self.models_by_id[match.model_id],
                    classification,
                    weights=self.weights,
                    quota_score=self._get_quota_score(match.model_id),
                    preference_score=self._get_preference_score(match.model_id),
                    reliability_score=self.reliability_scores.get(match.model_id),
                )
                for match in eligible_matches
            ]
            eligible_models.sort(key=lambda s: -s.total_score)

            if eligible_models:
                best = eligible_models[0]
                selected_model = best.model_id
                selected_provider = best.provider
                selected_model_info = self.models_by_id[selected_model]
            else:
                # No eligible models - fallback
                fallback_used = True
                fallback_reason = "No eligible models for this task"

        elif policy == RoutingPolicy.COST_EFFICIENT:
            # Sort by cost score (cheapest first among eligible)
            scored = [
                score_model(
                    m,
                    self.models_by_id[m.model_id],
                    classification,
                    weights=self.weights,
                    quota_score=self._get_quota_score(m.model_id),
                    preference_score=self._get_preference_score(m.model_id),
                    reliability_score=self.reliability_scores.get(m.model_id),
                )
                for m in eligible_matches
            ]
            scored.sort(key=lambda s: -s.components.cost_score)
            if scored:
                best = scored[0]
                selected_model = best.model_id
                selected_provider = best.provider
                selected_model_info = self.models_by_id[selected_model]

        elif policy == RoutingPolicy.LOW_LATENCY:
            scored = [
                score_model(
                    m,
                    self.models_by_id[m.model_id],
                    classification,
                    weights=self.weights,
                    quota_score=self._get_quota_score(m.model_id),
                    preference_score=self._get_preference_score(m.model_id),
                    reliability_score=self.reliability_scores.get(m.model_id),
                )
                for m in eligible_matches
            ]
            scored.sort(key=lambda s: -s.components.latency_score)
            if scored:
                best = scored[0]
                selected_model = best.model_id
                selected_provider = best.provider
                selected_model_info = self.models_by_id[selected_model]

        elif policy == RoutingPolicy.CODING_SPECIALIST:
            # Prefer models with tools and high quality for coding
            scored = [
                score_model(
                    m,
                    self.models_by_id[m.model_id],
                    classification,
                    weights=self.weights,
                    quota_score=self._get_quota_score(m.model_id),
                    preference_score=self._get_preference_score(m.model_id),
                    reliability_score=self.reliability_scores.get(m.model_id),
                )
                for m in eligible_matches
                if m.match_score > 0.5  # Must be reasonably capable
            ]
            scored.sort(
                key=lambda s: -(s.components.tool_compatibility + s.components.expected_quality)
            )
            if scored:
                best = scored[0]
                selected_model = best.model_id
                selected_provider = best.provider
                selected_model_info = self.models_by_id[selected_model]

        elif policy == RoutingPolicy.LOCAL_PREFERENCE:
            # Prefer local models (ollama, mock)
            local_models = [m for m in eligible_matches if m.provider in {"ollama", "mock"}]
            if local_models:
                scored = [
                    score_model(
                        m,
                        self.models_by_id[m.model_id],
                        classification,
                        weights=self.weights,
                        quota_score=self._get_quota_score(m.model_id),
                        preference_score=self._get_preference_score(m.model_id),
                        reliability_score=self.reliability_scores.get(m.model_id),
                    )
                    for m in local_models
                ]
                scored.sort(key=lambda s: -s.total_score)
                best = scored[0]
                selected_model = best.model_id
                selected_provider = best.provider
                selected_model_info = self.models_by_id[selected_model]
            else:
                # Fall back to auto
                fallback_used = True
                fallback_reason = "No local models available"

        elif policy == RoutingPolicy.PROVIDER_PREFERENCE:
            # User has a preferred provider - prefer models from that provider
            preferred_provider = (context.user_preferences or {}).get("preferred_provider")
            if preferred_provider:
                provider_models = [m for m in eligible_matches if m.provider == preferred_provider]
                if provider_models:
                    scored = [
                        score_model(
                            m,
                            self.models_by_id[m.model_id],
                            classification,
                            weights=self.weights,
                            quota_score=self._get_quota_score(m.model_id),
                            preference_score=self._get_preference_score(m.model_id),
                            reliability_score=self.reliability_scores.get(m.model_id),
                        )
                        for m in provider_models
                    ]
                    scored.sort(key=lambda s: -s.total_score)
                    best = scored[0]
                    selected_model = best.model_id
                    selected_provider = best.provider
                    selected_model_info = self.models_by_id[selected_model]
                else:
                    fallback_used = True
                    fallback_reason = (
                        f"No models available from preferred provider {preferred_provider}"
                    )
            else:
                fallback_used = True
                fallback_reason = "No preferred provider specified"

        elif policy == RoutingPolicy.BUDGET_RESTRICTED:
            # Prefer free/cheap models
            scored = [
                score_model(
                    m,
                    self.models_by_id[m.model_id],
                    classification,
                    weights=self.weights,
                    quota_score=self._get_quota_score(m.model_id),
                    preference_score=self._get_preference_score(m.model_id),
                    reliability_score=self.reliability_scores.get(m.model_id),
                )
                for m in eligible_matches
            ]
            scored.sort(key=lambda s: (-s.components.cost_score, -s.total_score))
            if scored:
                best = scored[0]
                selected_model = best.model_id
                selected_provider = best.provider
                selected_model_info = self.models_by_id[selected_model]

        # Build eligible models list for response
        eligible_model_scores = [
            score_model(
                m,
                self.models_by_id[m.model_id],
                classification,
                weights=self.weights,
                quota_score=self._get_quota_score(m.model_id),
                preference_score=self._get_preference_score(m.model_id),
                reliability_score=self.reliability_scores.get(m.model_id),
            )
            for m in eligible_matches
        ]
        eligible_model_scores.sort(key=lambda s: -s.total_score)

        # Build excluded models info
        excluded_info: list[dict[str, object]] = [
            {
                "model_id": m.model_id,
                "provider": m.provider,
                "reasons": list(m.exclusion_reasons),
            }
            for m in matches
            if not m.eligible
        ]

        # Build quota info
        quota_info = self._get_quota_info(selected_model or "")

        # Estimate cost and latency
        estimated_cost = None
        estimated_latency = None
        if selected_model_info:
            estimated_latency = selected_model_info.latency_ms
            price_in = selected_model_info.price_in
            price_out = selected_model_info.price_out
            if price_in is not None and price_out is not None:
                estimated_cost = (classification.estimated_input_tokens / 1000.0) * price_in + (
                    classification.estimated_output_tokens / 1000.0
                ) * price_out

        # Build explanation
        explanation_parts = []
        if selected_model:
            explanation_parts.append(f"Selected {selected_model} ({selected_provider})")
            if fallback_used:
                explanation_parts.append(f"Fallback: {fallback_reason}")
            if classification.complexity > 0.6:
                explanation_parts.append(f"High complexity task ({classification.complexity:.2f})")
            if classification.tool_requirement > 0:
                explanation_parts.append(f"Requires {len(context.tools or [])} tool(s)")
        else:
            explanation_parts.append("No model selected")
            if fallback_reason:
                explanation_parts.append(f"Reason: {fallback_reason}")

        return RouteDecision(
            selected_model=selected_model,
            selected_provider=selected_provider,
            selected_model_info=selected_model_info,
            confidence=classification.confidence,
            classification=classification,
            eligible_models=eligible_model_scores,
            excluded_models=excluded_info,
            policy=requested_policy,
            fallback_used=fallback_used,
            fallback_reason=fallback_reason,
            estimated_cost=estimated_cost,
            estimated_latency_ms=estimated_latency,
            quota_info=quota_info,
            decision_timestamp=datetime.now(UTC).isoformat(),
            explanation="; ".join(explanation_parts),
        )

    def _get_quota_score(self, model_id: str) -> float:
        """Get quota score for a model (1.0 = plenty available, 0.0 = exhausted)."""
        if not self.tracker:
            return 1.0  # Unknown quota = neutral
        info = self.models_by_id.get(model_id)
        provider = info.provider if info else ""
        model = info.id if info else model_id
        try:
            result = self.tracker.remaining(provider, model)
            if isinstance(result, dict):
                return 1.0 if result.get("available") else 0.0
        except Exception:
            pass
        return 0.5  # Unknown

    def _get_preference_score(self, model_id: str) -> float:
        """Get user preference score for a model."""
        return 0.0

    def _get_quota_info(self, model_id: str) -> dict[str, Any]:
        """Get quota information for a model."""
        if not self.tracker:
            return {"available": None, "reason": "quota tracking not configured"}
        info = self.models_by_id.get(model_id)
        provider = info.provider if info else ""
        model = info.id if info else model_id
        try:
            result = self.tracker.remaining(provider, model)
            if isinstance(result, dict):
                return {
                    "available": result.get("available"),
                    "reason": result.get("reason") or "unknown",
                }
        except Exception:
            pass
        return {"available": None, "reason": "unknown"}


def route_task(
    models: list[ModelInfo],
    task_description: str,
    *,
    tools: list[dict[str, Any]] | None = None,
    policy: RoutingPolicy = RoutingPolicy.AUTO,
    tracker: QuotaTracker | None = None,
    weights: dict[str, float] | None = None,
    preferred_model: str | None = None,
    estimated_input_tokens: int | None = None,
) -> RouteDecision:
    """Convenience function to route a single task.

    Args:
        models: Available models
        task_description: Natural language task description
        tools: Tool definitions available to the model
        policy: Routing policy to apply
        tracker: Quota tracker for quota-aware routing
        weights: Custom scoring weights
        preferred_model: User's preferred model (for manual routing)
        estimated_input_tokens: Estimated input token count

    Returns:
        RouteDecision with full routing information
    """
    router = ModelRouter(models, tracker=tracker, default_policy=policy, weights=weights)
    context = RoutingContext(
        task_description=task_description,
        messages=[{"role": "user", "content": task_description}],
        tools=tools,
        policy=policy,
        preferred_model=preferred_model,
        estimated_input_tokens=estimated_input_tokens,
    )
    return router.route(context)
