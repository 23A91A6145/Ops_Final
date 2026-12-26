from __future__ import annotations

import json
from pathlib import Path

import pytest

from ops.agents.base import (
    AgentBudget,
    AgentBudgetError,
    AgentContext,
    AgentPermissionError,
    CancellationToken,
    EventBus,
    EventKind,
    ModelAnswer,
    Permission,
    PermissionSet,
    checked_model_call,
)
from ops.agents.demo import run_forced_limit_demo
from ops.agents.orchestrator import (
    Orchestrator,
    OrchestratorState,
    StepOutcome,
    VerificationOutcome,
)
from ops.agents.planner import PlannerAgent, heuristic_plan, parse_plan
from ops.agents.reviewer import ReviewerAgent, static_findings
from ops.config import AppConfig, ProviderConfig
from ops.gateway.state import GatewayState
from ops.handoff.checkpoint import CheckpointStore
from ops.memory.files import MemoryAgent, MemoryStore
from ops.providers.base import ModelInfo


def _ctx(
    config: AppConfig,
    task: str,
    *,
    permissions: PermissionSet | None = None,
    budget: AgentBudget | None = None,
    metadata: dict[str, object] | None = None,
) -> AgentContext:
    return AgentContext(
        session_id="session-test",
        task=task,
        project_root=Path("."),
        permissions=permissions or PermissionSet.of(*Permission),
        budget=budget or AgentBudget(4096, 10.0, 1),
        cancellation=CancellationToken(),
        metadata=dict(metadata or {}),
    )


async def test_planner_parses_valid_json_and_rejects_bad_json(config: AppConfig) -> None:
    async def call(prompt: object) -> ModelAnswer:
        return ModelAnswer(
            text=json.dumps(
                {
                    "steps": [
                        {
                            "id": "inspect",
                            "title": "Inspect the retry path",
                            "type": "inspect",
                            "estimated_tokens": 300,
                            "estimated_seconds": 20,
                            "risk": "low",
                        },
                        {
                            "id": "fix",
                            "title": "Fix the retry path",
                            "type": "fix",
                            "estimated_tokens": 500,
                            "estimated_seconds": 40,
                            "risk": "high",
                        },
                    ],
                    "rationale": "Two safe steps.",
                }
            ),
            provider="mock",
            model="mock/strong",
            tokens=10,
        )

    planner = PlannerAgent(call=call, max_steps=4)
    result = await planner.run(_ctx(config, "Fix retry"))
    assert result.success
    plan = result.data["plan"]
    assert plan["source"] == "model"
    assert [step["id"] for step in plan["steps"]] == ["inspect", "fix"]
    assert result.tokens_used == 10

    bad = PlannerAgent(
        call=lambda prompt: _answer("not json", tokens=3),
        max_steps=4,
    )
    fallback = await bad.run(_ctx(config, "Fix retry"))
    assert fallback.data["plan"]["source"] == "heuristic"


async def _answer(text: str, *, tokens: int = 0) -> ModelAnswer:
    return ModelAnswer(text=text, tokens=tokens)


def test_parse_plan_caps_and_repairs_ids() -> None:
    plan = parse_plan(
        json.dumps(
            {
                "steps": [
                    {"id": "bad id", "title": "One", "type": "unknown", "risk": "wild"},
                    {"id": "bad id", "title": "Two", "type": "test", "risk": "high"},
                ]
            }
        ),
        max_steps=1,
    )
    assert plan is not None
    assert len(plan.steps) == 1
    assert plan.steps[0].id == "bad-id"
    assert plan.steps[0].type == "general"
    assert plan.steps[0].risk == "medium"


def test_heuristic_plan_marks_risky_edits() -> None:
    plan = heuristic_plan("Fix the auth migration bug", risky_keywords=["auth", "migration"])
    assert plan.source == "heuristic"
    assert any(step.risk == "high" for step in plan.steps)


async def test_agent_permissions_are_enforced(config: AppConfig) -> None:
    planner = PlannerAgent()
    with pytest.raises(AgentPermissionError):
        await planner.run(_ctx(config, "Plan this", permissions=PermissionSet()))
    reviewer = ReviewerAgent()
    with pytest.raises(AgentPermissionError):
        await reviewer.run(_ctx(config, "Review", permissions=PermissionSet()))


async def test_checked_model_call_times_out_within_budget() -> None:
    import asyncio

    async def slow(prompt: object) -> ModelAnswer:
        await asyncio.sleep(1)
        return ModelAnswer(text="late")

    ctx = _ctx(
        AppConfig(),
        "task",
        budget=AgentBudget(1024, 0.05, 0),
        permissions=PermissionSet.of(Permission.CALL_MODEL),
    )
    with pytest.raises(AgentBudgetError):
        await checked_model_call(slow, prompt=None, ctx=ctx)  # type: ignore[arg-type]


async def test_reviewer_blocks_high_severity_and_provider_mismatch(config: AppConfig) -> None:
    reviewer = ReviewerAgent(
        author_provider="mock",
        review_provider="mock",
        risky_keywords=["auth"],
    )
    ctx = _ctx(
        config,
        "Fix auth",
        metadata={"diff": "+ subprocess.run(cmd, shell=True)", "risk": "high"},
    )
    result = await reviewer.run(ctx)
    assert result.blocked
    assert any(finding.category == "shell" for finding in result.findings)
    assert any("provider matches" in finding.message for finding in result.findings)


def test_static_findings_scan_only_added_lines() -> None:
    removal = (
        "--- a/app.py\n"
        "+++ b/app.py\n"
        "@@ -1,3 +1,3 @@\n"
        "-value = eval(user_input)\n"
        "-subprocess.run(cmd, shell=True)\n"
        "+value = literal_eval(user_input)\n"
        "+subprocess.run(cmd)\n"
        " keep = 1\n"
    )
    assert static_findings(removal) == []

    addition = (
        "--- a/app.py\n"
        "+++ b/app.py\n"
        "@@ -1,2 +1,2 @@\n"
        "-value = literal_eval(user_input)\n"
        "+value = eval(user_input)\n"
    )
    assert any("eval" in finding.message for finding in static_findings(addition))

    raw = "subprocess.run(cmd, shell=True)"
    assert any(finding.category == "shell" for finding in static_findings(raw))


async def test_reviewer_allows_diff_that_removes_dangerous_code(config: AppConfig) -> None:
    reviewer = ReviewerAgent(
        author_provider="mock",
        review_provider="other",
        risky_keywords=["eval("],
    )
    diff = (
        "--- a/app.py\n"
        "+++ b/app.py\n"
        "@@ -1,2 +1,2 @@\n"
        "-value = eval(user_input)\n"
        "+value = int(user_input)\n"
    )
    ctx = _ctx(config, "Remove unsafe eval", metadata={"diff": diff})
    assert not reviewer.is_risky(diff, ctx.metadata)
    result = await reviewer.run(ctx)
    assert not result.blocked
    assert not any(finding.category == "logic" for finding in result.findings)


async def test_orchestrator_completes_multistep_task(config: AppConfig) -> None:
    calls: list[str] = []

    async def runner(ctx: AgentContext, step: object) -> StepOutcome:
        calls.append(str(step.id))
        return StepOutcome(
            summary=f"done {step.id}",
            success=True,
            diff="+ safe change\n",
            files_touched=["app.py"],
            router={"provider": "mock", "model": "mock/strong"},
        )

    async def verifier(root: Path) -> VerificationOutcome:
        return VerificationOutcome(True, "pytest: passed", data={"checks": []})

    checkpoints = CheckpointStore(config.storage.sqlite, config.storage.checkpoints)
    memory = MemoryAgent(MemoryStore(config.storage.memory, max_file_chars=20_000))
    events = EventBus()
    orchestrator = Orchestrator(
        config,
        reviewer=ReviewerAgent(require_diff_review=False),
        memory=memory,
        checkpoints=checkpoints,
        events=events,
        step_runner=runner,
        verifier=verifier,
    )
    run = await orchestrator.run("Add retry tests", project_root=".")
    assert run.state == OrchestratorState.DONE.value
    assert not run.blocked
    assert len(calls) == len(run.plan.steps)
    assert len(run.checkpoints) >= len(run.plan.steps)
    assert any(event["kind"] == EventKind.REVIEW_FINISHED.value for event in run.events)
    assert Path(config.storage.memory, run.workspace_id, run.session_id, "PLAN.md").exists()


async def test_resume_after_cancel_does_not_duplicate_completed_step(config: AppConfig) -> None:
    first_calls: list[str] = []
    resume_calls: list[str] = []
    checkpoints = CheckpointStore(config.storage.sqlite, config.storage.checkpoints)
    token = CancellationToken()
    events = EventBus()

    def cancel_after_first_checkpoint(event: object) -> None:
        if (
            getattr(event, "kind", "") == EventKind.CHECKPOINT_SAVED.value
            and getattr(event, "step_index", -1) == 0
        ):
            token.cancel()

    events.subscribe(cancel_after_first_checkpoint)

    async def first_runner(ctx: AgentContext, step: object) -> StepOutcome:
        first_calls.append(str(step.id))
        return StepOutcome(summary="first", diff="+ first\n", files_touched=["a.py"])

    first = Orchestrator(
        config,
        checkpoints=checkpoints,
        events=events,
        cancellation=token,
        step_runner=first_runner,
    )
    blocked = await first.run("Add retry tests", project_root=".", session_id="resume-test")
    assert blocked.state == OrchestratorState.BLOCKED.value
    assert len(first_calls) == 1

    async def resume_runner(ctx: AgentContext, step: object) -> StepOutcome:
        resume_calls.append(str(step.id))
        return StepOutcome(summary="resumed", diff="+ resumed\n", files_touched=["b.py"])

    second = Orchestrator(
        config,
        checkpoints=checkpoints,
        step_runner=resume_runner,
    )
    resumed = await second.resume("resume-test")
    assert resumed.state == OrchestratorState.DONE.value
    assert resumed.resumed
    assert len(resume_calls) == len(resumed.plan.steps) - 1
    assert set(resume_calls).isdisjoint(first_calls)


async def test_forced_limit_demo_switches_provider(config: AppConfig) -> None:
    async def verifier(root: Path) -> VerificationOutcome:
        return VerificationOutcome(True, "pytest: passed")

    payload = await run_forced_limit_demo(
        config,
        project_root=".",
        session_id="demo-test",
        verifier=verifier,
    )
    demo = payload["demo"]
    assert demo["provider_a_failures"] >= 1
    assert demo["provider_b_calls"] >= 1
    assert demo["model_switches"]
    assert demo["tests_passed"] is True
    assert payload["state"] == OrchestratorState.DONE.value


def test_planner_targets_resolve_virtual_model_for_real_provider(config: AppConfig) -> None:
    config.providers["mock"].enabled = False
    config.providers["ollama"] = ProviderConfig(
        enabled=True,
        kind="openai",
        base_url="http://127.0.0.1:11434/v1",
        models=["llama3.2:3b"],
    )
    state = GatewayState(config)
    targets = state._provider_targets("planner")
    ollama = [target for target in targets if target.provider == "ollama"]
    assert ollama and ollama[0].model == "ollama/llama3.2:3b"
    orchestrator = state.build_orchestrator(with_verifier=False)
    assert orchestrator.reviewer.review_provider is None


def test_planner_targets_use_catalog_model_when_config_models_empty(config: AppConfig) -> None:
    config.providers["mock"].enabled = False
    config.providers["ollama"] = ProviderConfig(
        enabled=True,
        kind="openai",
        base_url="http://127.0.0.1:11434/v1",
        models=[],
    )
    state = GatewayState(config)
    state.catalog.upsert_many(
        [
            ModelInfo(id="ollama/llama3.2:3b", provider="ollama", tools=True, free=True),
            ModelInfo(id="ollama/nomic-embed-text:latest", provider="ollama", free=True),
        ]
    )
    targets = state._provider_targets("planner")
    ollama = [target for target in targets if target.provider == "ollama"]
    assert ollama and ollama[0].model == "ollama/llama3.2:3b"
