from __future__ import annotations

import json
from pathlib import Path

from ops.config import AppConfig
from ops.gateway.state import GatewayState
from ops.providers.base import ChatMessage, ChatRequest, ModelInfo
from ops.router.classifier import classify_task
from ops.router.explain import DecisionLog
from ops.router.policy import Candidate, select_candidates
from ops.router.priors import Prior, Priors
from ops.router.scoring import base_score, prior_adjustment


def _request(content: str) -> ChatRequest:
    return ChatRequest(
        model="auto",
        messages=[ChatMessage(role="user", content=content)],
    )


def test_classifier_detects_test_fix_and_tool_context() -> None:
    request = _request("Fix the failing pytest test in test_quota.py")
    result = classify_task(request)
    assert result.task_type.value == "test_fix"
    assert result.confidence >= 0.65

    tool_request = ChatRequest(
        model="auto",
        messages=[ChatMessage(role="user", content="Continue")],
        tools=[{"type": "function", "function": {"name": "edit_file"}}],
    )
    assert "tool definitions" in " ".join(classify_task(tool_request).reasons)


def test_prior_adjustment_is_capped_and_tie_only(config: AppConfig) -> None:
    config.router.priors_enabled = True
    positive, reason = prior_adjustment(1.0, 1.0, 1.0, config.router)
    negative, _ = prior_adjustment(1.0, 1.0, 0.0, config.router)
    far, _ = prior_adjustment(1.0, 0.0, 1.0, config.router)
    assert reason == "prior tie-break 1.000"
    assert abs(positive) <= config.router.max_score_effect
    assert abs(negative) <= config.router.max_score_effect
    assert far == 0.0


def test_base_score_prefers_low_latency_for_fast_alias() -> None:
    info = ModelInfo(
        id="mock/strong",
        provider="mock",
        free=True,
        tools=True,
        quality=0.9,
        latency_ms=5.0,
    )
    score, reasons = base_score(info, "fast", _request("Say OK."))
    assert score > 900
    assert "lowest reported latency" in reasons


def test_priors_round_trip(tmp_path: Path) -> None:
    prior = Prior(
        task_type="test_fix",
        model="mock/strong",
        value=0.8,
        sources=("swebench", "tau-bench"),
        inputs=({"score": 0.8},),
    )
    path = Priors([prior]).save(tmp_path / "priors.yaml")
    loaded = Priors.load(path)
    assert loaded.get("test_fix", "mock/strong") == 0.8
    assert loaded.get("test_fix", "mock/missing") is None


def test_decision_log_records_classification_without_prompt(tmp_path: Path) -> None:
    request = _request("Fix the failing pytest test in test_quota.py")
    classification = classify_task(request)
    candidate = Candidate("mock", "mock/strong", "quality and availability", 2.4)
    log = DecisionLog(tmp_path / "explain.jsonl")
    entry = log.record(
        request_id="req-1",
        requested_model="auto",
        classification=classification,
        candidates=[candidate],
        selected=candidate,
        reason="selected by score",
    )
    assert entry["classification"]["task_type"] == "test_fix"
    raw = (tmp_path / "explain.jsonl").read_text(encoding="utf-8")
    assert "pytest" not in raw
    assert json.loads(raw.strip())["selected"]["model"] == "mock/strong"


def test_router_uses_prior_for_best_candidate(config: AppConfig, state: GatewayState) -> None:
    config.router.priors_enabled = True
    state.priors = Priors(
        [
            Prior(
                task_type="test_fix",
                model="mock/strong",
                value=1.0,
                sources=("swebench", "tau-bench"),
                inputs=(),
            )
        ]
    )
    request = _request("Fix the failing pytest test in test_quota.py")
    candidates = select_candidates(
        request,
        state.registry,
        state.catalog,
        state.tracker,
        state.config,
        priors=state.priors,
    )
    best = next(item for item in candidates if item.model == "mock/strong")
    assert any("prior tie-break" in item for item in best.reason.split(", "))
