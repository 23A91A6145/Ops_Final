"""Intelligent Model Optimizer - Phase 5.

Provides task classification, capability-aware model selection, cost/latency
optimization, quota-aware routing, intelligent fallback, and explainable
routing decisions.
"""

from .classifier import TaskClassification, classify_task
from .evaluator import BenchmarkSuite, EvaluationEngine, EvaluationResult
from .matcher import match_models_to_task
from .router import ModelRouter, RouteDecision, RoutingContext, RoutingPolicy, route_task
from .scorer import ModelScore, rank_models, score_model

__all__ = [
    "TaskClassification",
    "ModelScore",
    "ModelRouter",
    "RouteDecision",
    "RoutingContext",
    "RoutingPolicy",
    "EvaluationEngine",
    "EvaluationResult",
    "BenchmarkSuite",
    "classify_task",
    "match_models_to_task",
    "route_task",
    "score_model",
    "rank_models",
]
