from __future__ import annotations

from pathlib import Path

import pytest

from ops.config import ProviderConfig, default_config
from ops.gate.cost_gate import (
    CapExceeded,
    CostGate,
    GateMode,
    ModeChangeError,
    mode_from_config,
)
from ops.gate.privacy import (
    PrivacyGate,
    ProviderTraining,
    TrainingPolicy,
    classify_path,
    is_private_path,
    load_training_notes,
)
from ops.gateway.state import GatewayState
from ops.providers.base import ChatMessage, ChatRequest
from ops.router.policy import filter_candidates


def _paid(gate: CostGate, cost: float, *, provider: str = "paid") -> object:
    return gate.estimate(
        provider,
        "strong",
        prompt_tokens=1000,
        completion_tokens=1000,
        price_in_usd_per_1k=cost,
        price_out_usd_per_1k=0.0,
        free=False,
    )


def _free(gate: CostGate) -> object:
    return gate.estimate(
        "mock",
        "mid",
        prompt_tokens=1000,
        completion_tokens=1000,
        price_in_usd_per_1k=None,
        price_out_usd_per_1k=None,
        free=True,
    )


def test_mode_from_config() -> None:
    assert mode_from_config(free_only=True, require_paid_consent=True) == GateMode.FREE_ONLY
    assert mode_from_config(free_only=False, require_paid_consent=True) == GateMode.ASK_BEFORE_PAID
    assert mode_from_config(free_only=False, require_paid_consent=False) == GateMode.PAID_ALLOWED


def test_free_only_never_allows_paid() -> None:
    gate = CostGate(GateMode.FREE_ONLY, daily_cap_usd=10.0)
    decision = gate.decide(_paid(gate, 0.01))  # type: ignore[arg-type]
    assert decision.allowed is False
    assert "free_only" in decision.reason
    assert gate.decide(_free(gate)).allowed is True  # type: ignore[arg-type]
    with pytest.raises(ModeChangeError):
        gate.grant_consent("s1")


def test_ask_mode_requires_consent_then_allows() -> None:
    gate = CostGate(GateMode.ASK_BEFORE_PAID, daily_cap_usd=1.0)
    estimate = _paid(gate, 0.01)  # type: ignore[arg-type]
    first = gate.decide(estimate, session_id="s1")
    assert first.allowed is False
    assert first.needs_consent is True
    consent = gate.grant_consent("s1")
    assert consent.expires_at > consent.granted_at
    second = gate.decide(estimate, session_id="s1")
    assert second.allowed is True


def test_daily_cap_is_enforced_across_sessions() -> None:
    gate = CostGate(GateMode.PAID_ALLOWED, daily_cap_usd=0.10)
    first = _paid(gate, 0.06)  # type: ignore[arg-type]
    assert gate.decide(first, session_id="a").allowed is True
    gate.record_spend(first, session_id="a")  # type: ignore[arg-type]
    second = _paid(gate, 0.06)  # type: ignore[arg-type]
    decision = gate.decide(second, session_id="b")
    assert decision.allowed is False
    assert "cap" in decision.reason
    with pytest.raises(CapExceeded):
        gate.record_spend(second, session_id="b")  # type: ignore[arg-type]


def test_consent_expires() -> None:
    now = [1000.0]
    gate = CostGate(
        GateMode.ASK_BEFORE_PAID,
        daily_cap_usd=1.0,
        consent_ttl_seconds=10.0,
        clock=lambda: now[0],
    )
    estimate = _paid(gate, 0.01)  # type: ignore[arg-type]
    gate.grant_consent("s1")
    now[0] += 5
    assert gate.decide(estimate, session_id="s1").allowed is True
    now[0] += 10
    assert gate.has_consent("s1") is False
    assert gate.decide(estimate, session_id="s1").needs_consent is True


def test_mode_cannot_change_mid_run() -> None:
    gate = CostGate(GateMode.FREE_ONLY)
    gate.begin_run()
    with pytest.raises(ModeChangeError):
        gate.set_mode(GateMode.PAID_ALLOWED)
    gate.end_run()
    assert gate.set_mode(GateMode.PAID_ALLOWED) == GateMode.PAID_ALLOWED


def test_gate_persists_spend_and_consent(tmp_path: Path) -> None:
    path = tmp_path / "gate.json"
    first = CostGate(GateMode.PAID_ALLOWED, daily_cap_usd=1.0, store_path=path)
    first.grant_consent("s1")
    first.record_spend(_paid(first, 0.25), session_id="s1")  # type: ignore[arg-type]
    second = CostGate(GateMode.PAID_ALLOWED, daily_cap_usd=1.0, store_path=path)
    assert second.spent_today() == pytest.approx(0.25)
    assert second.has_consent("s1") is True


def _privacy_gate(**overrides: object) -> PrivacyGate:
    notes = {
        "local": ProviderTraining("local", TrainingPolicy.UNKNOWN),
        "safe": ProviderTraining("safe", TrainingPolicy.NO),
        "trained": ProviderTraining("trained", TrainingPolicy.YES),
        "feedback": ProviderTraining("feedback", TrainingPolicy.FEEDBACK),
        "unknown": ProviderTraining("unknown", TrainingPolicy.UNKNOWN),
    }
    return PrivacyGate(notes, **overrides)  # type: ignore[arg-type]


def test_private_allows_local_and_no_training_only() -> None:
    gate = _privacy_gate()
    assert gate.decide("local", private=True, local=True).allowed is True
    assert gate.decide("safe", private=True, local=False).allowed is True
    for provider in ("trained", "feedback", "unknown"):
        decision = gate.decide(provider, private=True, local=False)
        assert decision.allowed is False


def test_non_private_blocks_feedback_unless_allowed() -> None:
    gate = _privacy_gate()
    assert gate.decide("feedback", private=False, local=False).allowed is False
    allowed = _privacy_gate(allow_feedback_models=True)
    assert allowed.decide("feedback", private=False, local=False).allowed is True
    assert gate.decide("trained", private=False, local=False).allowed is True


def test_banner_warns_for_stealth_models_only_in_non_private_work() -> None:
    gate = _privacy_gate()
    assert gate.banner("unknown", private=False, local=False) is not None
    assert gate.banner("unknown", private=True, local=False) is None
    assert gate.banner("local", private=False, local=True) is None


def test_load_training_notes_and_private_paths(tmp_path: Path) -> None:
    path = tmp_path / "provider_training.yaml"
    path.write_text(
        """providers:
  groq:
    trains_on_prompts: no
    source_url: https://example.test/terms
    verified_on: 2026-12-01
  zen:
    trains_on_prompts: feedback
""",
        encoding="utf-8",
    )
    notes = load_training_notes(path)
    assert notes["groq"].policy == TrainingPolicy.NO
    assert notes["zen"].policy == TrainingPolicy.FEEDBACK
    assert notes["mock"].policy == TrainingPolicy.NO
    assert PrivacyGate(notes).policy_for("gemini").policy == TrainingPolicy.UNKNOWN

    assert is_private_path(".env")
    assert is_private_path("config/credentials.json")
    assert is_private_path("src/private/thing.py")
    assert not is_private_path("src/app.py")
    assert classify_path("secrets/key.txt").private is True
    assert classify_path("src/app.py").private is False


def test_private_filter_blocks_unknown_remote_provider() -> None:
    config = default_config(mock=True)
    config.mode.local_only = False
    config.providers["mock2"] = ProviderConfig(
        enabled=True, kind="mock", free=True, quality=0.7, latency_ms=0.0
    )
    state = GatewayState(config)
    notes = {
        "mock": ProviderTraining("mock", TrainingPolicy.NO),
        "mock2": ProviderTraining("mock2", TrainingPolicy.UNKNOWN),
    }
    gate = PrivacyGate(notes)
    request = ChatRequest(
        model="private",
        messages=[ChatMessage(role="user", content="fix the secret parser")],
    )
    kept, dropped = filter_candidates(
        request,
        state.registry,
        state.catalog,
        state.tracker,
        config,
        private=True,
        privacy_gate=gate,
    )
    assert kept
    assert all(item.provider == "mock" for item in kept)
    assert any(item.provider == "mock2" for item in dropped)
