"""Task Classification Engine - Phase 5.

Classifies incoming coding-agent requests into task categories with
complexity, capability, and modality assessments. Deterministic and
explainable - does not depend on any external model.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import Any

from ops.providers.base import ChatMessage, ChatRequest
from ops.router.classifier import TaskType as RouterTaskType
from ops.router.classifier import classify_task as router_classify_task


class TaskCategory(StrEnum):
    """Task categories for intelligent model selection."""

    GENERAL_CODING = "general_coding"
    COMPLEX_ENGINEERING = "complex_engineering"
    ARCHITECTURE = "architecture"
    DEBUGGING = "debugging"
    CODE_REVIEW = "code_review"
    TESTING = "testing"
    RESEARCH = "research"
    DOCUMENTATION = "documentation"
    DATA_ANALYSIS = "data_analysis"
    REPOSITORY_ANALYSIS = "repository_analysis"
    SIMPLE_QUESTION = "simple_question"
    LONG_CONTEXT_ANALYSIS = "long_context_analysis"


# Mapping from Phase 5 categories to existing router task types
_CATEGORY_TO_ROUTER_TYPE: dict[str, str] = {
    TaskCategory.GENERAL_CODING.value: "code_edit",
    TaskCategory.COMPLEX_ENGINEERING.value: "code_edit",
    TaskCategory.ARCHITECTURE.value: "architecture",
    TaskCategory.DEBUGGING.value: "debug",
    TaskCategory.CODE_REVIEW.value: "code_edit",
    TaskCategory.TESTING.value: "tests",
    TaskCategory.RESEARCH.value: "research",
    TaskCategory.DOCUMENTATION.value: "documentation",
    TaskCategory.DATA_ANALYSIS.value: "data",
    TaskCategory.REPOSITORY_ANALYSIS.value: "analysis",
    TaskCategory.SIMPLE_QUESTION.value: "other",
    TaskCategory.LONG_CONTEXT_ANALYSIS.value: "analysis",
}


@dataclass(frozen=True)
class TaskClassification:
    """Result of classifying a task for model selection."""

    category: TaskCategory
    task_type: str
    confidence: float
    complexity: float  # 0.0 - 1.0
    context_requirement: str  # "low", "medium", "high", "very_high"
    reasoning_requirement: float  # 0.0 - 1.0
    tool_requirement: float  # 0.0 - 1.0
    structured_output_requirement: float  # 0.0 - 1.0
    modality_requirement: str  # "text", "text+code", "multimodal"
    estimated_input_tokens: int
    estimated_output_tokens: int
    latency_sensitivity: float  # 0.0 - 1.0
    cost_sensitivity: float  # 0.0 - 1.0
    reasons: tuple[str, ...]
    alternatives: tuple[dict[str, Any], ...] = ()

    def as_dict(self) -> dict[str, object]:
        return {
            "category": self.category.value,
            "task_type": self.task_type,
            "confidence": self.confidence,
            "complexity": self.complexity,
            "context_requirement": self.context_requirement,
            "reasoning_requirement": self.reasoning_requirement,
            "tool_requirement": self.tool_requirement,
            "structured_output_requirement": self.structured_output_requirement,
            "modality_requirement": self.modality_requirement,
            "estimated_input_tokens": self.estimated_input_tokens,
            "estimated_output_tokens": self.estimated_output_tokens,
            "latency_sensitivity": self.latency_sensitivity,
            "cost_sensitivity": self.cost_sensitivity,
            "reasons": list(self.reasons),
            "alternatives": [dict(a) for a in self.alternatives],
        }


def _map_to_category(task_type: RouterTaskType) -> TaskCategory:
    """Map a router task type to a Phase 5 task category."""
    reverse_map = {v: k for k, v in _CATEGORY_TO_ROUTER_TYPE.items()}
    return TaskCategory(reverse_map.get(task_type.value, TaskCategory.GENERAL_CODING.value))


def _map_to_router_type(category: TaskCategory) -> RouterTaskType:
    """Map a Phase 5 category to a router task type."""
    return RouterTaskType(_CATEGORY_TO_ROUTER_TYPE.get(category.value, "code_edit"))


def _estimate_complexity(text: str, has_tools: bool) -> float:
    """Estimate task complexity (0.0 - 1.0) from text content."""
    score = 0.0
    text_lower = text.lower()

    # Length factor
    length = len(text)
    if length > 2000:
        score += 0.3
    elif length > 1000:
        score += 0.2
    elif length > 500:
        score += 0.1

    # Complexity keywords
    complexity_keywords = [
        "refactor",
        "architecture",
        "design",
        "system",
        "optimize",
        "debug",
        "race condition",
        "deadlock",
        "memory leak",
        "security",
        "vulnerability",
        "encryption",
        "authentication",
        "migrate",
        "upgrade",
        "dependency",
        "version",
    ]
    matches = sum(1 for kw in complexity_keywords if kw in text_lower)
    score += min(matches * 0.1, 0.3)

    # Tool usage increases complexity
    if has_tools:
        score += 0.2

    return max(0.0, min(1.0, score))


def _estimate_context_requirement(text: str) -> str:
    """Estimate context window requirement."""
    length = len(text)
    if length > 3000:
        return "very_high"
    if length > 1500:
        return "high"
    if length > 500:
        return "medium"
    return "low"


def _estimate_reasoning(text: str) -> float:
    """Estimate reasoning requirement (0.0 - 1.0)."""
    reasoning_keywords = [
        "why",
        "because",
        "reasoning",
        "logic",
        "deduce",
        "infer",
        "analyze",
        "evaluate",
        "compare",
        "trade-off",
        "decision",
        "algorithm",
        "complexity",
        "proof",
        "verify",
    ]
    text_lower = text.lower()
    matches = sum(1 for kw in reasoning_keywords if kw in text_lower)
    return max(0.0, min(1.0, matches * 0.15 + len(text) / 5000.0))


def classify_task(
    task_description: str,
    *,
    tools: list[dict[str, Any]] | None = None,
    expected_output_format: str | None = None,
    modalities: tuple[str, ...] | None = None,
    user_preferences: dict[str, Any] | None = None,
) -> TaskClassification:
    """Classify a task for model selection.

    Deterministic, explainable classification using keyword matching,
    prototype embeddings, and heuristic analysis. Does not require any
    external model.
    """
    tools = tools or []
    modalities = modalities or ("text",)
    user_preferences = user_preferences or {}

    # Build a synthetic ChatRequest for the router classifier
    req = ChatRequest(model="auto", messages=[ChatMessage(role="user", content=task_description)])

    router_classification = router_classify_task(req)

    # Map to our category system
    category = _map_to_category(router_classification.task_type)

    # Compute detailed attributes
    text = task_description
    complexity = _estimate_complexity(text, bool(tools))
    context_req = _estimate_context_requirement(text)
    reasoning_req = _estimate_reasoning(text)
    tool_req = min(1.0, len(tools) * 0.33) if tools else 0.0
    structured_req = 0.8 if expected_output_format == "json" else 0.0

    # Estimate tokens (rough heuristic: ~4 chars per token)
    est_input = max(1, len(text) // 4)
    est_output = max(1, est_input // 2)  # Assume output is about half input

    # Latency sensitivity: simple questions need fast answers
    latency_sensitivity = 0.8 if category == TaskCategory.SIMPLE_QUESTION else 0.4
    if category == TaskCategory.DEBUGGING:
        latency_sensitivity = max(latency_sensitivity, 0.7)

    # Cost sensitivity: simple tasks should be cheap
    cost_sensitivity = (
        0.8 if category in {TaskCategory.SIMPLE_QUESTION, TaskCategory.TESTING} else 0.4
    )

    # Build reasons
    reasons: list[str] = []
    reasons.append(f"Classified as {category.value}")
    if complexity > 0.6:
        reasons.append(f"High complexity ({complexity:.2f})")
    if reasoning_req > 0.5:
        reasons.append(f"High reasoning requirement ({reasoning_req:.2f})")
    if tool_req > 0:
        reasons.append(f"Requires {len(tools)} tool(s)")
    if context_req in {"high", "very_high"}:
        reasons.append(f"High context requirement ({context_req})")

    alternatives: list[dict[str, object]] = []
    for alt in router_classification.alternatives:
        alt_category = _map_to_category(RouterTaskType(alt.task_type))
        alternatives.append(
            {
                "category": alt_category.value,
                "confidence": alt.confidence,
                "reason": alt.reason,
            }
        )

    return TaskClassification(
        category=category,
        task_type=router_classification.task_type.value,
        confidence=router_classification.confidence,
        complexity=complexity,
        context_requirement=context_req,
        reasoning_requirement=reasoning_req,
        tool_requirement=tool_req,
        structured_output_requirement=structured_req,
        modality_requirement="+".join(modalities),
        estimated_input_tokens=est_input,
        estimated_output_tokens=est_output,
        latency_sensitivity=latency_sensitivity,
        cost_sensitivity=cost_sensitivity,
        reasons=tuple(reasons),
        alternatives=tuple(alternatives),
    )
