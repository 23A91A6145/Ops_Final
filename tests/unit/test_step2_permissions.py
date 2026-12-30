from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
from httpx import AsyncClient

from ops.agents.base import AgentContext, Permission
from ops.agents.coding import execute_actions
from ops.agents.orchestrator import Orchestrator, OrchestratorState, StepOutcome
from ops.agents.permissions import AgentMode, PermissionPolicy, RuleAction, policy_from_rules
from ops.agents.planner import PlanStep
from ops.agents.workspace import Workspace
from ops.config import AppConfig
from ops.gateway.studio import _local_first_run

PASSWORD = "correct horse battery staple"


def _write_runner():
    async def runner(ctx: AgentContext, step: PlanStep) -> StepOutcome:
        workspace = Workspace(ctx.project_root)
        changes, outputs, records, pending = execute_actions(
            workspace,
            [{"op": "write_file", "path": "app.py", "content": "value = 2\n"}],
            allow_write=ctx.permissions.can(Permission.WRITE_FILES),
            staged=True,
        )
        return StepOutcome(
            summary=f"edit {step.title}",
            success=True,
            diff="\n".join(change.diff for change in changes if change.diff),
            files_touched=[change.path for change in changes],
            tool_outputs=outputs,
            data={
                "actions": records,
                "pending_actions": pending,
                "staged": bool(pending),
            },
        )

    return runner


def test_default_policy_allows_safe_work_and_gates_risky_actions() -> None:
    policy = PermissionPolicy()
    assert policy.decide("shell", "pytest -q").action is RuleAction.ALLOW
    assert policy.decide("shell", "rm -rf /tmp/ops-danger").action is RuleAction.DENY
    assert policy.decide("shell", "git push origin main").action is RuleAction.ASK
    assert policy.decide("fs.write", "src/app.py").action is RuleAction.ALLOW
    assert policy.decide("fs.write", ".env").action is RuleAction.DENY
    assert policy.decide("fs.write", "config/.env.local").action is RuleAction.DENY


def test_rules_deny_wins_and_plan_mode_is_read_only() -> None:
    policy = policy_from_rules(
        [
            {"tool": "fs.write", "match": "src/**", "action": "allow"},
            {"tool": "fs.write", "match": "src/secrets/**", "action": "deny"},
            {"tool": "shell", "match": "make *", "action": "ask"},
        ]
    )
    assert policy.decide("fs.write", "src/ok.py").action is RuleAction.ALLOW
    assert policy.decide("fs.write", "src/secrets/key.py").action is RuleAction.DENY
    assert policy.decide("shell", "make test").action is RuleAction.ASK
    plan_write = policy.decide("fs.write", "src/ok.py", mode=AgentMode.PLAN)
    assert plan_write.action is RuleAction.DENY
    assert "read-only" in plan_write.reason
    assert policy.decide("shell", "pytest -q", mode=AgentMode.PLAN).action is RuleAction.DENY
    with pytest.raises(ValueError):
        policy_from_rules([{"tool": "unknown", "match": "*", "action": "allow"}])
    with pytest.raises(ValueError):
        policy_from_rules([{"tool": "shell", "match": "*", "action": "maybe"}])


async def test_plan_mode_cannot_write_files(config: AppConfig, tmp_path: Path) -> None:
    project = tmp_path / "project"
    project.mkdir()
    (project / "app.py").write_text("value = 1\n", encoding="utf-8")
    seen: list[bool] = []

    async def runner(ctx: AgentContext, step: PlanStep) -> StepOutcome:
        seen.append(ctx.permissions.can(Permission.WRITE_FILES))
        return await _write_runner()(ctx, step)

    orchestrator = Orchestrator(config, step_runner=runner, mode="plan")
    run = await orchestrator.run("Change the value", project_root=project, session_id="plan-session")

    assert seen and not any(seen)
    assert (project / "app.py").read_text(encoding="utf-8") == "value = 1\n"
    assert run.mode == "plan"
    assert run.as_dict()["mode"] == "plan"
    assert run.steps[0]["actions"][0]["ok"] is False
    assert "write permission" in run.steps[0]["actions"][0]["error"]


async def test_policy_deny_blocks_and_ask_requires_approval(
    config: AppConfig, tmp_path: Path
) -> None:
    project = tmp_path / "project"
    project.mkdir()
    (project / "app.py").write_text("value = 1\n", encoding="utf-8")

    denied_policy = policy_from_rules(
        [{"tool": "fs.write", "match": "app.py", "action": "deny"}]
    )
    denied = Orchestrator(config, step_runner=_write_runner(), policy=denied_policy)
    blocked = await denied.run("Change the value", project_root=project, session_id="deny-session")
    assert blocked.state == OrchestratorState.BLOCKED.value
    assert "permission denied" in blocked.summary
    assert (project / "app.py").read_text(encoding="utf-8") == "value = 1\n"

    ask_policy = policy_from_rules([{"tool": "fs.write", "match": "app.py", "action": "ask"}])
    asked = Orchestrator(config, step_runner=_write_runner(), policy=ask_policy)
    waiting = await asked.run("Change the value", project_root=project, session_id="ask-session")
    assert waiting.state == OrchestratorState.AWAITING_APPROVAL.value
    assert waiting.pending_approval
    assert (project / "app.py").read_text(encoding="utf-8") == "value = 1\n"
    records = asked.approvals.list(session_id="ask-session")
    assert records and records[0].state == "pending"


async def test_first_run_welcome_endpoints_and_demo_work_without_account(
    client: AsyncClient, app, config: AppConfig
) -> None:
    status = await client.get("/v1/ops/auth/status")
    assert status.status_code == 200
    assert status.json() == {
        "enabled": True,
        "has_users": False,
        "signed_in": False,
        "user": None,
    }

    dashboard = await client.get("/v1/ops/studio/dashboard")
    assert dashboard.status_code == 200, dashboard.text
    settings = await client.get("/v1/ops/studio/settings")
    assert settings.status_code == 200, settings.text
    onboarding = await client.get("/v1/ops/studio/onboarding")
    assert onboarding.status_code == 200, onboarding.text

    saved = await client.put(
        "/v1/ops/studio/settings",
        json={"providers": {"mock": {"enabled": True}}},
    )
    assert saved.status_code == 200, saved.text

    session_info = await client.get("/v1/ops/auth/session")
    assert session_info.status_code == 200, session_info.text
    assert session_info.json()["user"] is None

    demo = await client.post("/v1/ops/demo/run", json={})
    assert demo.status_code == 200, demo.text
    payload = demo.json()
    assert payload["state"] == "DONE"
    assert payload["demo"]["model_switches"]
    assert payload["demo"]["tests_passed"] is False

    signup = await client.post(
        "/v1/ops/auth/signup",
        json={"email": "owner@example.com", "password": PASSWORD},
    )
    assert signup.status_code == 200, signup.text
    client.cookies.clear()
    closed = await client.get("/v1/ops/studio/dashboard")
    assert closed.status_code == 401
    assert (await client.post("/v1/ops/demo/run", json={})).status_code == 401

    state = app.state.gateway
    remote = SimpleNamespace(client=SimpleNamespace(host="203.0.113.5"))
    state.auth.delete_account(state.auth.authenticate("owner@example.com", PASSWORD))
    local = SimpleNamespace(client=SimpleNamespace(host="127.0.0.1"))
    assert _local_first_run(state, local) is True
    assert _local_first_run(state, remote) is False


async def test_terminal_enforces_deny_and_ask_rules(client: AsyncClient) -> None:
    denied = await client.post(
        "/v1/ops/workspace/terminal",
        json={"command": "rm -rf /tmp/ops-permission-test"},
    )
    assert denied.status_code == 403
    assert denied.json()["error"]["code"] == "permission_denied"

    ask = await client.post(
        "/v1/ops/workspace/terminal",
        json={"command": "git push origin main"},
    )
    assert ask.status_code == 409
    assert ask.json()["error"]["code"] == "approval_required"

    allowed = await client.post(
        "/v1/ops/workspace/terminal",
        json={"command": f"{sys.executable} -c pass"},
    )
    assert allowed.status_code == 200
