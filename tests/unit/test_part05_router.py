from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

from ops.config import AppConfig
from ops.gateway.state import GatewayState
from ops.providers.base import ChatMessage, ChatRequest, ModelInfo
from ops.quota.limits import LimitRegistry, LimitRule
from ops.router.cascade import CascadeLevel, plan_cascade
from ops.router.classifier import TaskType, classify_task
from ops.router.policy import filter_candidates
from ops.router.scoring import expiry_urgency, quota_pressure

FIXTURES = Path(__file__).parent.parent / "fixtures"


def _request(content: str, **ops: object) -> ChatRequest:
    return ChatRequest(
        model="auto",
        messages=[ChatMessage(role="user", content=content)],
        ops=ops or None,
    )


def _models() -> list[ModelInfo]:
    return [
        ModelInfo(
            id="mock/weak",
            provider="mock",
            context_window=2048,
            tools=False,
            free=True,
            quality=0.25,
            latency_ms=5.0,
        ),
        ModelInfo(
            id="mock/mid",
            provider="mock",
            context_window=8192,
            tools=True,
            free=True,
            quality=0.65,
            latency_ms=15.0,
        ),
        ModelInfo(
            id="mock/strong",
            provider="mock",
            context_window=32768,
            tools=True,
            free=True,
            quality=0.95,
            latency_ms=30.0,
        ),
        ModelInfo(
            id="mock/paid",
            provider="mock",
            context_window=32768,
            tools=True,
            free=False,
            price_in=0.001,
            price_out=0.002,
            quality=0.99,
            latency_ms=40.0,
        ),
    ]


def _prepare(state: GatewayState) -> None:
    provider = state.registry.get("mock")
    provider.models = _models()


def test_classifier_reaches_accuracy_target_on_20_labelled_prompts() -> None:
    rows = json.loads((FIXTURES / "part05_labelled_prompts.json").read_text(encoding="utf-8"))
    correct = 0
    for row in rows:
        result = classify_task(_request(str(row["text"])))
        correct += int(result.task_type.value == row["label"])
    accuracy = correct / len(rows)
    assert accuracy >= 0.8


def test_classifier_stage_two_returns_alternatives_and_abstains() -> None:
    result = classify_task(_request("continue"))
    assert result.abstain is True
    assert result.task_type == TaskType.OTHER
    result = classify_task(_request("summarise the architecture decision record"))
    assert len(result.alternatives) >= 2
    assert result.alternatives[0].reason


def test_hard_constraints_drop_models_with_reasons(config: AppConfig, state: GatewayState) -> None:
    _prepare(state)
    tool_request = ChatRequest(
        model="auto",
        messages=[ChatMessage(role="user", content="Implement a route")],
        tools=[{"type": "function", "function": {"name": "edit"}}],
    )
    kept, dropped = filter_candidates(
        tool_request,
        state.registry,
        state.catalog,
        state.tracker,
        config,
        est_tokens=100,
    )
    assert "mock/weak" in {item.model for item in dropped}
    assert any("tools" in item.reason for item in dropped)
    assert "mock/strong" in {item.model for item in kept}

    config.mode.free_only = False
    kept, dropped = filter_candidates(
        _request("Say OK."),
        state.registry,
        state.catalog,
        state.tracker,
        config,
        est_tokens=100,
    )
    assert "mock/paid" in {item.model for item in dropped}
    assert any("paid consent" in item.reason for item in dropped)


def test_context_and_pin_constraints(config: AppConfig, state: GatewayState) -> None:
    _prepare(state)
    _, dropped = filter_candidates(
        _request("Say OK."),
        state.registry,
        state.catalog,
        state.tracker,
        config,
        est_tokens=8000,
    )
    assert any("context window" in item.reason for item in dropped)

    kept, dropped = filter_candidates(
        _request("Say OK.", pin="mock/strong"),
        state.registry,
        state.catalog,
        state.tracker,
        config,
        est_tokens=100,
    )
    assert [item.model for item in kept] == ["mock/strong"]
    assert dropped


def test_quota_drop_reason_includes_block(config: AppConfig, state: GatewayState) -> None:
    _prepare(state)
    state.tracker.block("mock", "mock/strong", 60)
    _, dropped = filter_candidates(
        _request("Say OK."),
        state.registry,
        state.catalog,
        state.tracker,
        config,
        est_tokens=100,
    )
    strong = next(item for item in dropped if item.model == "mock/strong")
    assert "blocked" in strong.reason


def test_quota_pressure_and_expiry_urgency_are_bounded(config: AppConfig) -> None:
    now = datetime.now(UTC).timestamp()
    low = quota_pressure(
        {"requests_used": 1, "requests_limit": 10, "next_reset": now + 3600}, now=now
    )
    high = quota_pressure(
        {"requests_used": 9, "requests_limit": 10, "next_reset": now + 60}, now=now
    )
    assert 0.0 <= low < high <= 4.0

    rule = LimitRule(
        provider="mock",
        model="mock/strong",
        rpm=None,
        rpd=None,
        tpm=None,
        tpd=None,
        window=None,
        reset_timezone=None,
        source_url="UNKNOWN",
        verified_on="2026-12-01",
        confidence="low",
        expires_at=(datetime.now(UTC).date() + timedelta(days=1)).isoformat(),
    )
    from ops.quota.tracker import QuotaTracker

    tracker = QuotaTracker(LimitRegistry([rule]))
    urgency = expiry_urgency(tracker, "mock", "mock/strong", now=now)
    assert 0.0 < urgency <= 1.0


def test_cascade_prefers_local_for_eligible_steps(config: AppConfig, state: GatewayState) -> None:
    _prepare(state)
    kept, _ = filter_candidates(
        _request("Add unit tests"),
        state.registry,
        state.catalog,
        state.tracker,
        config,
        est_tokens=100,
    )
    plan = plan_cascade(TaskType.TEST_FIX, kept, config.router, allow_paid=False)
    levels = [step.level.value for step in plan.steps]
    assert levels[0] == CascadeLevel.L0.value
    assert CascadeLevel.L3.value not in levels
    assert plan.candidates
