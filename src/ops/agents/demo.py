"""Forced-limit resume demo using two deterministic mock providers."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from ops.agents.base import AgentContext
from ops.agents.executor import ModelStepRunner
from ops.agents.model import ProviderTarget, ResilientModelCall
from ops.agents.orchestrator import Orchestrator, StepOutcome, VerifierFn
from ops.agents.planner import PlanStep
from ops.config import AppConfig
from ops.handoff.checkpoint import CheckpointStore
from ops.memory.files import MemoryAgent, MemoryStore
from ops.providers.mock import MockProvider

DEMO_TASK = "Add retry tests and verify them"


class ForcedLimitStepRunner:
    def __init__(self, call: ResilientModelCall) -> None:
        self.call = call
        self.model_runner = ModelStepRunner(call)

    async def __call__(self, ctx: AgentContext, step: PlanStep) -> StepOutcome:
        outcome = await self.model_runner(ctx, step)
        outcome.router["switches"] = list(self.call.switches)
        outcome.router["reason"] = (
            "switched from provider A after rate_limit; continued on provider B"
            if self.call.switches
            else "provider A stayed within limits"
        )
        outcome.data["last_error"] = self.call.last_error
        return outcome


async def run_forced_limit_demo(
    config: AppConfig,
    *,
    project_root: str | Path = ".",
    session_id: str | None = None,
    verifier: VerifierFn | None = None,
) -> dict[str, Any]:
    provider_a = MockProvider(provider_id="demo-a")
    provider_b = MockProvider(provider_id="demo-b")
    provider_a.fail_queue = ["rate_limit"] * 20
    providers = {"demo-a": provider_a, "demo-b": provider_b}
    call = ResilientModelCall(
        [
            ProviderTarget("demo-a", "demo-a/strong"),
            ProviderTarget("demo-b", "demo-b/strong"),
        ],
        providers.__getitem__,
    )
    checkpoints = CheckpointStore(
        config.storage.sqlite,
        config.storage.checkpoints,
        max_patch_bytes=config.handoff.max_patch_bytes,
    )
    memory = MemoryAgent(
        MemoryStore(config.storage.memory, max_file_chars=config.memory.max_file_chars)
    )
    orchestrator = Orchestrator(
        config,
        checkpoints=checkpoints,
        memory=memory,
        step_runner=ForcedLimitStepRunner(call),
        verifier=verifier,
    )
    run = await orchestrator.run(
        DEMO_TASK,
        project_root=project_root,
        session_id=session_id or "demo-forced-limit",
    )
    provider_a_calls = len(provider_a.calls)
    provider_b_calls = len(provider_b.calls)
    return {
        **run.as_dict(),
        "demo": {
            "task": DEMO_TASK,
            "provider_a_failures": len(provider_a.failures),
            "provider_a_calls": provider_a_calls,
            "provider_b_calls": provider_b_calls,
            "model_switches": list(call.switches),
            "explanation": (
                "Provider A hit a rate limit. Ops checkpointed after the step, "
                "switched to provider B, and continued the plan."
            ),
            "tests_passed": bool(run.verification.get("passed", False)),
        },
    }
