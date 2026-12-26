"""Monitor agent: read-only run metrics and budget warnings."""

from __future__ import annotations

from ops.agents.base import (
    AgentContext,
    AgentResult,
    EventKind,
    PermissionSet,
)


class MonitorAgent:
    name = "monitor"
    permissions = PermissionSet()

    def __init__(self, *, warn_fraction: float = 0.8) -> None:
        self.warn_fraction = warn_fraction

    async def run(self, ctx: AgentContext) -> AgentResult:
        ctx.cancellation.raise_if_cancelled()
        budget = ctx.budget
        warnings: list[str] = []
        if budget.tokens_used >= budget.max_tokens * self.warn_fraction:
            warnings.append("token budget above 80%")
        if budget.elapsed_seconds >= budget.max_seconds * self.warn_fraction:
            warnings.append("time budget above 80%")
        if budget.exhausted:
            warnings.append("budget exhausted")
        data = {
            "tokens_used": budget.tokens_used,
            "tokens_max": budget.max_tokens,
            "seconds_elapsed": round(budget.elapsed_seconds, 2),
            "seconds_max": budget.max_seconds,
            "retries": budget.retries,
            "warnings": warnings,
        }
        return AgentResult(
            agent=self.name,
            success=not budget.exhausted,
            blocked=budget.exhausted,
            summary="; ".join(warnings) if warnings else "budget healthy",
            data=data,
            tokens_used=0,
        )


def monitor_event_data(result: AgentResult) -> dict[str, object]:
    return {"kind": EventKind.MONITOR_REPORT.value, "summary": result.summary, **result.data}
