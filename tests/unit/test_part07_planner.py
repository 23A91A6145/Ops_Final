from __future__ import annotations

from ops.planner.deadline import (
    INFEASIBLE_OPTIONS,
    Capacity,
    PlanPolicy,
    plan_schedule,
    replan,
)
from ops.planner.estimate import StepObservation, estimate_steps, safety_multiplier_for

NOW = 1_000_000.0


def _steps(count: int = 2):  # type: ignore[no-untyped-def]
    return estimate_steps(
        "fix the failing retry tests",
        task_type="test_fix",
        max_steps=count,
        safety_multiplier=1.0,
    )


def _capacity(**overrides: object) -> Capacity:
    values: dict[str, object] = {
        "provider": "mock",
        "model": "small",
        "free": True,
        "requests_remaining": 20,
        "tokens_remaining": 100_000,
        "available": True,
    }
    values.update(overrides)
    return Capacity(**values)  # type: ignore[arg-type]


def test_estimate_is_pessimistic_without_history() -> None:
    estimates = estimate_steps("add tests for the parser", task_type="tests")
    assert estimates
    for step in estimates:
        assert step.is_estimate is True
        assert step.tokens_p90 >= step.tokens_p50
        assert step.seconds_p90 >= step.seconds_p50
        assert step.basis == "heuristic"
        assert step.samples == 0
    assert safety_multiplier_for(0) > safety_multiplier_for(100)


def test_history_shrinks_safety_multiplier() -> None:
    history = [StepObservation("tests", "mock", "edit", tokens=400, seconds=20) for _ in range(20)]
    cold = estimate_steps("add tests", task_type="tests")
    warm = estimate_steps("add tests", task_type="tests", history=history)
    cold_edit = next(step for step in cold if step.type == "edit")
    warm_edit = next(step for step in warm if step.type == "edit")
    assert warm_edit.basis == "history"
    assert warm_edit.samples == 20
    assert warm_edit.tokens_p50 < cold_edit.tokens_p50
    assert warm_edit.confidence in {"medium", "high"}


def test_file_sizes_increase_token_estimates() -> None:
    small = estimate_steps("edit the module", task_type="code_edit")
    large = estimate_steps(
        "edit the module",
        task_type="code_edit",
        files=[("a.py", 100_000), ("b.py", 50_000)],
    )
    assert sum(step.tokens_p50 for step in large) > sum(step.tokens_p50 for step in small)


def test_enough_quota_finishes_on_time() -> None:
    plan = plan_schedule(
        "fix tests",
        _steps(),
        [_capacity()],
        now=NOW,
        deadline=NOW + 10_000,
    )
    assert plan.feasible is True
    assert plan.needs_paid is False
    assert len(plan.schedule) == len(plan.estimates)
    assert plan.eta_p50 <= plan.deadline
    assert plan.eta_p90 >= plan.eta_p50
    assert plan.confidence_label in {"high", "medium"}


def test_tight_quota_waits_for_reset_before_deadline() -> None:
    plan = plan_schedule(
        "fix tests",
        _steps(3),
        [_capacity(requests_remaining=1, reset_at=NOW + 600)],
        now=NOW,
        deadline=NOW + 10_000,
    )
    assert plan.feasible is True
    assert any(item.waited_seconds > 0 for item in plan.schedule)
    waiting = next(item for item in plan.schedule if item.waited_seconds > 0)
    assert waiting.start >= NOW + 600
    assert any(risk.code == "waiting_for_reset" for risk in plan.risks)


def test_impossible_deadline_returns_options() -> None:
    plan = plan_schedule(
        "investigate a quota regression",
        _steps(4),
        [_capacity()],
        now=NOW,
        deadline=NOW + 1,
    )
    assert plan.feasible is False
    assert plan.options == INFEASIBLE_OPTIONS
    assert any(risk.code == "deadline_missed" for risk in plan.risks)
    assert plan.summary().startswith("estimate:")


def test_no_quota_and_no_reset_is_infeasible() -> None:
    plan = plan_schedule(
        "fix tests",
        _steps(),
        [_capacity(available=False, reset_at=None)],
        now=NOW,
        deadline=NOW + 10_000,
    )
    assert plan.feasible is False
    assert any(risk.code == "no_feasible_model" for risk in plan.risks)


def test_free_only_never_selects_paid_model() -> None:
    paid = _capacity(
        provider="paid",
        model="strong",
        free=False,
        price_in_usd_per_1k=1.0,
        price_out_usd_per_1k=2.0,
        latency_ms=0.0,
    )
    free = _capacity(model="slow", latency_ms=5_000.0)
    plan = plan_schedule("fix tests", _steps(), [paid, free], now=NOW, deadline=NOW + 10_000)
    assert plan.needs_paid is False
    assert all(item.provider == "mock" for item in plan.schedule)


def test_paid_requires_consent_and_cap() -> None:
    paid = _capacity(
        provider="paid",
        model="strong",
        free=False,
        price_in_usd_per_1k=1.0,
        price_out_usd_per_1k=1.0,
    )
    free = _capacity(model="slow", latency_ms=30_000.0)
    blocked = plan_schedule(
        "fix tests",
        _steps(),
        [paid, free],
        now=NOW,
        deadline=NOW + 1_000_000,
        policy=PlanPolicy(
            free_only=False,
            require_paid_consent=True,
            paid_consent=False,
            daily_paid_cap_usd=1.0,
        ),
    )
    assert blocked.needs_paid is False
    allowed = plan_schedule(
        "fix tests",
        _steps(),
        [paid, free],
        now=NOW,
        deadline=NOW + 1_000_000,
        policy=PlanPolicy(
            free_only=False,
            require_paid_consent=True,
            paid_consent=True,
            daily_paid_cap_usd=1.0,
        ),
    )
    assert allowed.needs_paid is True
    capped = plan_schedule(
        "fix tests",
        _steps(),
        [paid],
        now=NOW,
        deadline=NOW + 1_000_000,
        policy=PlanPolicy(
            free_only=False,
            require_paid_consent=False,
            daily_paid_cap_usd=0.0001,
            spent_today_usd=0.0,
        ),
    )
    assert capped.feasible is False


def test_private_blocks_remote_unknown_but_allows_local() -> None:
    remote = _capacity(provider="remote", model="cloud", local=False, trains_on_prompts="unknown")
    local = _capacity(provider="ollama", model="local", local=True, trains_on_prompts="no")
    plan = plan_schedule(
        "fix tests",
        _steps(),
        [remote, local],
        now=NOW,
        deadline=NOW + 10_000,
        policy=PlanPolicy(private=True),
    )
    assert all(item.provider == "ollama" for item in plan.schedule)


def test_replan_widens_p90_after_drift() -> None:
    steps = _steps(3)
    plan = plan_schedule("fix tests", steps, [_capacity()], now=NOW, deadline=NOW + 10_000)
    first = plan.schedule[0]
    replanned = replan(
        plan,
        first.step_id,
        actual_seconds=first.finish - first.start + 500,
        actual_tokens=first.tokens,
        remaining_steps=steps[1:],
        capacities=[_capacity()],
    )
    assert any(risk.code == "estimate_drift" for risk in replanned.risks)
    assert replanned.now >= first.finish + 500
    assert replanned.eta_p90 >= replanned.eta_p50
