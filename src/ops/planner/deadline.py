"""Deadline-aware scheduling with ETA confidence and re-planning.

The scheduler follows Appendix A.4 of the Ops plan: for every step it builds the
set of feasible model options (including "wait until the quota resets"), picks
the option with the earliest finish time, then risk, then cost, consumes quota
in a simulated state, and advances the clock. Impossible deadlines never fail
silently; they return concrete options.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import UTC, datetime

from ops.planner.estimate import StepEstimate

INFEASIBLE_OPTIONS = (
    "reduce scope to the steps that fit the deadline",
    "use a local model so no quota is consumed",
    "wait for the next quota reset",
    "ask for paid consent for a faster model",
)

_RISK_RANK = {"low": 0, "medium": 1, "high": 2}


@dataclass(frozen=True)
class Capacity:
    """A model's usable capacity at planning time."""

    provider: str
    model: str
    free: bool = True
    price_in_usd_per_1k: float = 0.0
    price_out_usd_per_1k: float = 0.0
    latency_ms: float = 0.0
    quality: float = 0.5
    requests_remaining: int | None = None
    tokens_remaining: int | None = None
    reset_at: float | None = None
    available: bool = True
    local: bool = False
    trains_on_prompts: str = "unknown"

    @property
    def key(self) -> str:
        return f"{self.provider}|{self.model}"

    def cost_for(self, tokens: int) -> float:
        blended = (self.price_in_usd_per_1k + self.price_out_usd_per_1k) / 2.0
        return max(0.0, tokens / 1000.0 * blended)


@dataclass(frozen=True)
class PlanPolicy:
    """Gate and consent settings that constrain the schedule."""

    free_only: bool = True
    require_paid_consent: bool = True
    paid_consent: bool = False
    daily_paid_cap_usd: float = 0.0
    spent_today_usd: float = 0.0
    private: bool = False

    @property
    def paid_budget_left(self) -> float:
        return max(0.0, self.daily_paid_cap_usd - self.spent_today_usd)


@dataclass(frozen=True)
class Assignment:
    step_id: str
    step_type: str
    title: str
    provider: str
    model: str
    start: float
    finish: float
    tokens: int
    cost_usd: float
    paid: bool
    waited_seconds: float
    risk: str
    reason: str
    is_estimate: bool = True

    def as_dict(self) -> dict[str, object]:
        return {
            "step_id": self.step_id,
            "step_type": self.step_type,
            "title": self.title,
            "provider": self.provider,
            "model": self.model,
            "start": self.start,
            "finish": self.finish,
            "start_iso": _iso(self.start),
            "finish_iso": _iso(self.finish),
            "tokens": self.tokens,
            "cost_usd": round(self.cost_usd, 6),
            "paid": self.paid,
            "waited_seconds": round(self.waited_seconds, 2),
            "risk": self.risk,
            "reason": self.reason,
            "is_estimate": self.is_estimate,
        }


@dataclass(frozen=True)
class Risk:
    code: str
    severity: str
    message: str

    def as_dict(self) -> dict[str, str]:
        return {"code": self.code, "severity": self.severity, "message": self.message}


@dataclass(frozen=True)
class Plan:
    task: str
    now: float
    deadline: float
    estimates: tuple[StepEstimate, ...]
    schedule: tuple[Assignment, ...]
    eta_p50: float
    eta_p90: float
    confidence: float
    confidence_label: str
    risks: tuple[Risk, ...]
    needs_paid: bool
    feasible: bool
    options: tuple[str, ...]
    policy: PlanPolicy
    is_estimate: bool = True

    def as_dict(self) -> dict[str, object]:
        return {
            "task": self.task,
            "now": self.now,
            "deadline": self.deadline,
            "deadline_iso": _iso(self.deadline),
            "schedule": [item.as_dict() for item in self.schedule],
            "estimates": [item.as_dict() for item in self.estimates],
            "eta_p50": self.eta_p50,
            "eta_p90": self.eta_p90,
            "eta_p50_iso": _iso(self.eta_p50),
            "eta_p90_iso": _iso(self.eta_p90),
            "confidence": round(self.confidence, 3),
            "confidence_label": self.confidence_label,
            "risks": [item.as_dict() for item in self.risks],
            "needs_paid": self.needs_paid,
            "feasible": self.feasible,
            "options": list(self.options),
            "is_estimate": self.is_estimate,
            "summary": self.summary(),
        }

    def summary(self) -> str:
        state = "on time" if self.feasible else "at risk"
        paid = " paid step required" if self.needs_paid else ""
        return (
            f"estimate: {state}; eta p50 {self.eta_p50:.0f} / p90 {self.eta_p90:.0f}; "
            f"confidence {self.confidence_label}{paid}"
        )


@dataclass
class _Sim:
    capacity: Capacity
    requests: int | None
    tokens: int | None
    reset_at: float | None
    available: bool

    @classmethod
    def from_capacity(cls, capacity: Capacity) -> _Sim:
        return cls(
            capacity=capacity,
            requests=capacity.requests_remaining,
            tokens=capacity.tokens_remaining,
            reset_at=capacity.reset_at,
            available=capacity.available,
        )


def _iso(value: float) -> str:
    return datetime.fromtimestamp(value, tz=UTC).isoformat()


def _private_blocked(capacity: Capacity) -> bool:
    if capacity.local:
        return False
    return capacity.trains_on_prompts.strip().lower() != "no"


def _paid_allowed(capacity: Capacity, policy: PlanPolicy, cost: float) -> tuple[bool, str]:
    paid = not capacity.free
    if not paid:
        return True, "free model"
    if policy.free_only:
        return False, "free_only blocks paid model"
    if policy.require_paid_consent and not policy.paid_consent:
        return False, "paid consent required"
    if cost > policy.paid_budget_left + 1e-9:
        return False, f"daily paid cap {policy.daily_paid_cap_usd:.4f} exhausted"
    return True, "paid model with consent and cap"


def _option(
    step: StepEstimate,
    sim: _Sim,
    start: float,
    deadline: float,
    policy: PlanPolicy,
) -> Assignment | None:
    capacity = sim.capacity
    tokens = step.tokens_p50
    cost = capacity.cost_for(tokens)
    allowed, policy_reason = _paid_allowed(capacity, policy, cost)
    if not allowed:
        return None
    if policy.private and _private_blocked(capacity):
        return None
    duration = step.seconds_p50 + max(0.0, capacity.latency_ms) / 1000.0

    can_now = sim.available and (sim.requests is None or sim.requests > 0)
    if can_now and sim.tokens is not None and sim.tokens < tokens:
        can_now = False

    if can_now:
        finish = start + duration
        return Assignment(
            step_id=step.id,
            step_type=step.type,
            title=step.title,
            provider=capacity.provider,
            model=capacity.model,
            start=start,
            finish=finish,
            tokens=tokens,
            cost_usd=cost,
            paid=not capacity.free,
            waited_seconds=0.0,
            risk=step.risk,
            reason=policy_reason,
        )

    if sim.reset_at is not None and sim.reset_at > start:
        wait = sim.reset_at - start
        finish = sim.reset_at + duration
        return Assignment(
            step_id=step.id,
            step_type=step.type,
            title=step.title,
            provider=capacity.provider,
            model=capacity.model,
            start=sim.reset_at,
            finish=finish,
            tokens=tokens,
            cost_usd=cost,
            paid=not capacity.free,
            waited_seconds=wait,
            risk="medium" if step.risk == "low" else step.risk,
            reason=f"wait for quota reset; {policy_reason}",
        )
    return None


def _consume(sim: _Sim, assignment: Assignment) -> None:
    if assignment.waited_seconds > 0:
        sim.available = True
        sim.requests = None
        sim.tokens = None
        sim.reset_at = None
    if sim.requests is not None:
        sim.requests = max(0, sim.requests - 1)
    if sim.tokens is not None:
        sim.tokens = max(0, sim.tokens - assignment.tokens)


def _confidence(
    schedule: list[Assignment],
    estimates: list[StepEstimate],
    eta_p50: float,
    eta_p90: float,
    deadline: float,
    needs_paid: bool,
) -> tuple[float, str]:
    value = 0.85
    low = sum(1 for item in estimates if item.confidence == "low")
    value -= 0.08 * low
    if any(item.waited_seconds > 0 for item in schedule):
        value -= 0.08
    if needs_paid:
        value -= 0.12
    if eta_p50 > deadline:
        value -= 0.35
    elif eta_p90 > deadline:
        value -= 0.15
    value -= 0.01 * len(schedule)
    value = max(0.05, min(0.95, value))
    if value >= 0.7:
        label = "high"
    elif value >= 0.45:
        label = "medium"
    else:
        label = "low"
    return value, label


def _risks(
    schedule: list[Assignment],
    estimates: list[StepEstimate],
    eta_p50: float,
    eta_p90: float,
    deadline: float,
    needs_paid: bool,
) -> list[Risk]:
    risks: list[Risk] = []
    if eta_p50 > deadline:
        risks.append(
            Risk(
                "deadline_missed",
                "high",
                f"estimate finishes {eta_p50 - deadline:.0f}s after the deadline",
            )
        )
    elif eta_p90 > deadline:
        risks.append(
            Risk(
                "deadline_at_risk",
                "medium",
                f"p90 estimate finishes {eta_p90 - deadline:.0f}s after the deadline",
            )
        )
    if any(item.waited_seconds > 0 for item in schedule):
        risks.append(
            Risk("waiting_for_reset", "medium", "the schedule waits for at least one quota reset")
        )
    if needs_paid:
        risks.append(
            Risk("needs_paid", "medium", "the schedule includes a paid step and needs consent")
        )
    if any(item.confidence == "low" for item in estimates):
        risks.append(
            Risk("cold_start", "low", "at least one step has little or no calibrated history")
        )
    if any(item.risk == "high" for item in schedule):
        risks.append(Risk("risky_step", "medium", "the task contains a high-risk step"))
    return risks


def plan_schedule(
    task: str,
    steps: list[StepEstimate],
    capacities: list[Capacity],
    *,
    now: float,
    deadline: float,
    policy: PlanPolicy | None = None,
) -> Plan:
    """Schedule ``steps`` across ``capacities`` before ``deadline``."""

    active = policy or PlanPolicy()
    sims = [_Sim.from_capacity(capacity) for capacity in capacities]
    schedule: list[Assignment] = []
    current = now
    infeasible = False
    for step in steps:
        options: list[Assignment] = []
        for sim in sims:
            option = _option(step, sim, current, deadline, active)
            if option is not None:
                options.append(option)
        if not options:
            infeasible = True
            break
        best = min(
            options,
            key=lambda item: (
                item.finish,
                _RISK_RANK.get(item.risk, 2),
                item.cost_usd,
                item.model,
            ),
        )
        schedule.append(best)
        for sim in sims:
            if sim.capacity.key == f"{best.provider}|{best.model}":
                _consume(sim, best)
                break
        current = max(current, best.finish)

    eta_p50 = current if schedule else now
    slack = sum(max(0.0, item.seconds_p90 - item.seconds_p50) for item in steps)
    eta_p90 = eta_p50 + slack
    needs_paid = any(item.paid for item in schedule)
    confidence, label = _confidence(schedule, steps, eta_p50, eta_p90, deadline, needs_paid)
    risks = _risks(schedule, steps, eta_p50, eta_p90, deadline, needs_paid)
    feasible = not infeasible and len(schedule) == len(steps) and eta_p50 <= deadline
    options_out = () if feasible else INFEASIBLE_OPTIONS
    if infeasible:
        risks.append(
            Risk("no_feasible_model", "high", "no model can run the remaining steps in time")
        )
    return Plan(
        task=task,
        now=now,
        deadline=deadline,
        estimates=tuple(steps),
        schedule=tuple(schedule),
        eta_p50=eta_p50,
        eta_p90=eta_p90,
        confidence=confidence,
        confidence_label=label,
        risks=tuple(risks),
        needs_paid=needs_paid,
        feasible=feasible,
        options=options_out,
        policy=active,
    )


def replan(
    plan: Plan,
    completed_step_id: str,
    *,
    actual_seconds: float,
    actual_tokens: int,
    remaining_steps: list[StepEstimate],
    capacities: list[Capacity],
    now: float | None = None,
    drift_threshold: float = 1.5,
    drift_widen: float = 1.3,
) -> Plan:
    """Re-plan after a step finishes, widening p90 when actuals drift."""

    completed = next((item for item in plan.schedule if item.step_id == completed_step_id), None)
    start = completed.start if completed else plan.now
    completed_at = start + max(0.0, actual_seconds)
    baseline = next((item for item in plan.estimates if item.id == completed_step_id), None)
    drifted = baseline is not None and actual_seconds > baseline.seconds_p50 * drift_threshold
    if drifted:
        remaining_steps = [
            replace(
                step,
                seconds_p90=round(step.seconds_p90 * drift_widen, 2),
                tokens_p90=int(round(step.tokens_p90 * drift_widen)),
            )
            for step in remaining_steps
        ]
    adjusted = [
        replace(
            capacity,
            tokens_remaining=(
                max(0, capacity.tokens_remaining - max(0, actual_tokens))
                if capacity.tokens_remaining is not None
                and completed is not None
                and capacity.provider == completed.provider
                and capacity.model == completed.model
                else capacity.tokens_remaining
            ),
            requests_remaining=(
                max(0, capacity.requests_remaining - 1)
                if capacity.requests_remaining is not None
                and completed is not None
                and capacity.provider == completed.provider
                and capacity.model == completed.model
                else capacity.requests_remaining
            ),
        )
        for capacity in capacities
    ]
    start_at = max(completed_at, now) if now is not None else completed_at
    policy = plan.policy
    if completed is not None and completed.paid:
        policy = replace(policy, spent_today_usd=policy.spent_today_usd + completed.cost_usd)
    replanned = plan_schedule(
        plan.task,
        remaining_steps,
        adjusted,
        now=start_at,
        deadline=plan.deadline,
        policy=policy,
    )
    if drifted:
        replanned = replace(
            replanned,
            risks=replanned.risks
            + (
                Risk(
                    "estimate_drift",
                    "medium",
                    "the completed step took longer than its p50 estimate; p90 widened",
                ),
            ),
            eta_p90=round(replanned.eta_p90 * drift_widen, 2),
        )
    return replanned
