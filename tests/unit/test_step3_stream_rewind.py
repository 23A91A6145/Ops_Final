from __future__ import annotations

import time
from pathlib import Path

import pytest
from httpx import AsyncClient

from ops.agents.base import AgentContext
from ops.agents.coding import execute_actions
from ops.agents.orchestrator import Orchestrator, StepOutcome
from ops.agents.permissions import policy_from_rules
from ops.agents.planner import PlanStep
from ops.agents.reviewer import ReviewerAgent
from ops.agents.workspace import Workspace
from ops.config import AppConfig
from ops.gateway.state import GatewayState

PASSWORD = "correct horse battery staple"
EMAIL = "owner@example.com"


async def _signup(client: AsyncClient) -> dict[str, str]:
    response = await client.post("/v1/ops/auth/signup", json={"email": EMAIL, "password": PASSWORD})
    assert response.status_code == 200, response.text
    return {"x-ops-csrf": str(response.json()["csrf"])}


async def test_approval_file_decisions_api(client: AsyncClient, app) -> None:
    state: GatewayState = app.state.gateway
    headers = await _signup(client)
    owner = state.auth.authenticate(EMAIL, PASSWORD)
    assert owner is not None
    approval = state.approvals.create(
        session_id="files-session",
        run_id="files-run",
        step_index=0,
        action="agent_patch",
        risk="high",
        summary="touch two files",
        diff="--- a/a.py\n+++ b/a.py\n--- a/b.py\n+++ b/b.py\n",
        payload={
            "actions": [
                {"op": "write_file", "path": "a.py", "content": "a = 1\n"},
                {"op": "write_file", "path": "b.py", "content": "b = 1\n"},
            ]
        },
        user_id=owner.id,
        workspace_id=owner.workspace_id,
    )
    missing_csrf = await client.post(
        f"/v1/ops/approvals/{approval.approval_id}/files",
        json={"path": "a.py", "decision": "accept"},
    )
    assert missing_csrf.status_code == 403
    invalid = await client.post(
        f"/v1/ops/approvals/{approval.approval_id}/files",
        headers=headers,
        json={"path": "missing.py", "decision": "accept"},
    )
    assert invalid.status_code == 422
    assert invalid.json()["error"]["code"] == "invalid_file_decision"

    accepted = await client.post(
        f"/v1/ops/approvals/{approval.approval_id}/files",
        headers=headers,
        json={"path": "a.py", "decision": "accept"},
    )
    assert accepted.status_code == 200, accepted.text
    rejected = await client.post(
        f"/v1/ops/approvals/{approval.approval_id}/files",
        headers=headers,
        json={"path": "b.py", "decision": "reject"},
    )
    assert rejected.status_code == 200, rejected.text
    assert rejected.json()["payload"]["file_decisions"] == {
        "a.py": "accepted",
        "b.py": "rejected",
    }
    assert rejected.json()["state"] == "pending"
    missing = await client.post(
        "/v1/ops/approvals/appr-missing/files",
        headers=headers,
        json={"path": "a.py", "decision": "accept"},
    )
    assert missing.status_code == 404


@pytest.mark.asyncio
async def test_orchestrator_applies_only_accepted_approval_files(
    config: AppConfig, tmp_path: Path
) -> None:
    root = tmp_path / "project"
    root.mkdir()
    (root / "a.py").write_text("a = 0\n", encoding="utf-8")
    (root / "b.py").write_text("b = 0\n", encoding="utf-8")

    async def runner(ctx: AgentContext, step: PlanStep) -> StepOutcome:
        if step.type != "edit":
            return StepOutcome(summary="noop", success=True)
        changes, _outputs, records, pending = execute_actions(
            Workspace(ctx.project_root),
            [
                {"op": "write_file", "path": "a.py", "content": "a = 1\n"},
                {"op": "write_file", "path": "b.py", "content": "b = 1\n"},
            ],
            allow_write=True,
            staged=True,
        )
        return StepOutcome(
            summary="edit both files",
            success=True,
            diff="\n".join(change.diff for change in changes),
            files_touched=[change.path for change in changes],
            data={"actions": records, "pending_actions": pending, "staged": True},
        )

    policy = policy_from_rules(
        [{"tool": "fs.write", "match": "*.py", "action": "ask"}]
    )
    orchestrator = Orchestrator(
        config,
        step_runner=runner,
        policy=policy,
        reviewer=ReviewerAgent(require_diff_review=False),
        verifier=None,
    )
    waiting = await orchestrator.run(
        "Update both files", project_root=root, session_id="files-session"
    )
    assert waiting.pending_approval
    approval = orchestrator.approvals.get(waiting.pending_approval)
    assert approval is not None
    orchestrator.approvals.decide_file(
        approval.approval_id, "a.py", "accept", actor="tester"
    )
    orchestrator.approvals.decide_file(
        approval.approval_id, "b.py", "reject", actor="tester"
    )
    orchestrator.approvals.decide(approval.approval_id, "approve", actor="tester")
    resumed = await orchestrator.resume("files-session")
    assert resumed.state == "DONE"
    assert (root / "a.py").read_text(encoding="utf-8") == "a = 1\n"
    assert (root / "b.py").read_text(encoding="utf-8") == "b = 0\n"


@pytest.mark.asyncio
async def test_checkpoint_rewind_restores_session_files(
    client: AsyncClient, app, tmp_path: Path
) -> None:
    state: GatewayState = app.state.gateway
    headers = await _signup(client)
    owner = state.auth.authenticate(EMAIL, PASSWORD)
    assert owner is not None
    project_root = state.config.tasks.workspace_root
    project = Path(project_root) / "rewind-demo"
    project.mkdir(parents=True)
    target = project / "app.py"
    target.write_text("value = 1\n", encoding="utf-8")

    def digest(text: str) -> str:
        import hashlib

        return hashlib.sha256(text.encode("utf-8")).hexdigest()

    def record_change(before: str, after: str) -> str:
        target.write_text(after, encoding="utf-8")
        recorded = state.workspace_history.record(
            workspace_id=owner.workspace_id,
            project_root=str(project.resolve()),
            path="app.py",
            action="write",
            before_exists=True,
            before_content=before,
            before_sha256=digest(before),
            after_sha256=digest(after),
            diff=f"-{before}+{after}",
            actor_id=owner.id,
            session_id="rewind-session",
            origin="agent",
        )
        return recorded.change_id

    first = record_change("value = 1\n", "value = 2\n")
    time.sleep(0.01)
    checkpoint = state.checkpoints.save(
        session_id="rewind-session",
        run_id="rewind-run",
        step_index=0,
        summary="after step 0",
        state="step_loop",
        payload={"project_root": str(project.resolve())},
        user_id=owner.id,
        workspace_id=owner.workspace_id,
    )
    time.sleep(0.01)
    second = record_change("value = 2\n", "value = 3\n")
    assert target.read_text(encoding="utf-8") == "value = 3\n"

    unconfirmed = await client.post(
        f"/v1/ops/checkpoints/rewind-session/rewind",
        headers=headers,
        json={"checkpoint_id": checkpoint.checkpoint_id},
    )
    assert unconfirmed.status_code == 409
    assert unconfirmed.json()["error"]["code"] == "confirmation_required"

    missing = await client.post(
        "/v1/ops/checkpoints/rewind-session/rewind",
        headers=headers,
        json={"checkpoint_id": "ckpt-missing", "confirm": True},
    )
    assert missing.status_code == 404

    rewound = await client.post(
        "/v1/ops/checkpoints/rewind-session/rewind",
        headers=headers,
        json={"checkpoint_id": checkpoint.checkpoint_id, "confirm": True},
    )
    assert rewound.status_code == 200, rewound.text
    body = rewound.json()
    assert body["rewound"] is True
    assert [item["change_id"] for item in body["rolled_back"]] == [second]
    assert target.read_text(encoding="utf-8") == "value = 2\n"
    changes = state.workspace_history.list(
        workspace_id=owner.workspace_id,
        project_root=str(project.resolve()),
        session_id="rewind-session",
    )
    assert any(item.origin == "rollback" for item in changes)
    events = await client.get("/v1/ops/agents/rewind-session/events")
    assert events.status_code == 200, events.text
    kinds = [item["kind"] for item in events.json()["events"]]
    assert "checkpoint_rewound" in kinds
    assert first != second
