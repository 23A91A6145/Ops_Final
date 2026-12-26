from __future__ import annotations

from pathlib import Path

import pytest
from httpx import AsyncClient

from ops.agents.base import AgentContext
from ops.agents.coding import execute_actions
from ops.agents.orchestrator import Orchestrator, StepOutcome
from ops.agents.planner import PlanStep
from ops.agents.reviewer import ReviewerAgent
from ops.agents.workspace import Workspace
from ops.agents.workspace_history import WorkspaceHistoryStore
from ops.config import AppConfig
from ops.gateway.state import GatewayState

PASSWORD = "correct horse battery staple"
EMAIL = "owner@example.com"


async def _agent_apply(
    config: AppConfig,
    store: WorkspaceHistoryStore,
    root: Path,
    *,
    session_id: str = "agent-session",
    task_id: str = "task-agent",
    content: str = "value = 2\n",
    workspace_id: str = "workspace-a",
) -> None:
    async def runner(ctx: AgentContext, step: PlanStep) -> StepOutcome:
        if step.type != "edit":
            return StepOutcome(summary="noop", success=True)
        changes, _outputs, records, pending = execute_actions(
            Workspace(root),
            [{"op": "write_file", "path": "app.py", "content": content}],
            allow_write=True,
            staged=True,
        )
        return StepOutcome(
            summary="updated app.py",
            success=True,
            diff="\n".join(change.diff for change in changes),
            files_touched=[change.path for change in changes],
            data={"actions": records, "pending_actions": pending},
        )

    orchestrator = Orchestrator(
        config,
        workspace_history=store,
        reviewer=ReviewerAgent(require_diff_review=False),
        step_runner=runner,
        verifier=None,
    )
    await orchestrator.run(
        "Update value",
        project_root=str(root),
        session_id=session_id,
        task_id=task_id,
        workspace_id=workspace_id,
        user_id="user-a",
    )


@pytest.mark.asyncio
async def test_agent_applied_change_is_recorded_with_ownership(
    config: AppConfig, tmp_path: Path
) -> None:
    root = tmp_path / "project"
    root.mkdir()
    (root / "app.py").write_text("value = 1\n", encoding="utf-8")
    store = WorkspaceHistoryStore(config.storage.sqlite)

    await _agent_apply(config, store, root)

    records = store.list(workspace_id="workspace-a", project_root=str(root))
    assert len(records) == 1
    record = records[0]
    assert record.origin == "agent"
    assert record.path == "app.py"
    assert record.session_id == "agent-session"
    assert record.task_id == "task-agent"
    assert record.run_id
    assert record.agent_id == "coding"
    assert record.before_content == "value = 1\n"
    assert record.after_sha256 != record.before_sha256
    assert "-value = 1" in record.diff and "+value = 2" in record.diff


@pytest.mark.asyncio
async def test_history_reopens_after_restart_and_paginates(
    config: AppConfig, tmp_path: Path
) -> None:
    root = tmp_path / "project"
    root.mkdir()
    (root / "app.py").write_text("value = 1\n", encoding="utf-8")
    first = WorkspaceHistoryStore(config.storage.sqlite)
    await _agent_apply(config, first, root, session_id="session-1")
    await _agent_apply(config, first, root, session_id="session-2")

    reopened = WorkspaceHistoryStore(config.storage.sqlite)
    assert reopened.count(workspace_id="workspace-a", project_root=str(root)) == 2
    page = reopened.list(workspace_id="workspace-a", project_root=str(root), limit=1, offset=1)
    assert len(page) == 1
    assert (
        reopened.count(workspace_id="workspace-a", project_root=str(root), session_id="session-1")
        == 1
    )
    assert reopened.list(workspace_id="workspace-b") == []


@pytest.mark.asyncio
async def test_rollback_preview_detects_safe_and_conflicting_states(
    client: AsyncClient, state: GatewayState, tmp_path: Path
) -> None:
    state.config.auth.enabled = False
    project = tmp_path / "project"
    project.mkdir()
    (project / "app.py").write_text("value = 1\n", encoding="utf-8")
    store = state.workspace_history
    await _agent_apply(state.config, store, project, workspace_id=state.auth.default_workspace_id())
    record = store.list(workspace_id=state.auth.default_workspace_id())[0]

    preview = await client.post(
        "/v1/ops/workspace/rollback/preview",
        json={"change_id": record.change_id, "root": str(project)},
    )
    assert preview.status_code == 200, preview.text
    body = preview.json()
    assert body["can_rollback"] is True
    assert body["reason"] == "unchanged"
    assert "-value = 2" in body["diff"] and "+value = 1" in body["diff"]
    assert body["session_id"] == "agent-session"

    (project / "app.py").write_text("value = 9\n", encoding="utf-8")
    conflict = await client.post(
        "/v1/ops/workspace/rollback/preview",
        json={"change_id": record.change_id, "root": str(project)},
    )
    assert conflict.status_code == 200
    assert conflict.json()["can_rollback"] is False
    assert conflict.json()["reason"] == "modified"

    (project / "app.py").unlink()
    missing = await client.post(
        "/v1/ops/workspace/rollback/preview",
        json={"change_id": record.change_id, "root": str(project)},
    )
    assert missing.status_code == 200
    assert missing.json()["reason"] == "missing"


@pytest.mark.asyncio
async def test_rollback_requires_confirmation_and_records_event(
    client: AsyncClient, state: GatewayState, tmp_path: Path
) -> None:
    state.config.auth.enabled = False
    project = tmp_path / "project"
    project.mkdir()
    (project / "app.py").write_text("value = 1\n", encoding="utf-8")
    store = state.workspace_history
    await _agent_apply(state.config, store, project, workspace_id=state.auth.default_workspace_id())
    record = store.list(workspace_id=state.auth.default_workspace_id())[0]

    unconfirmed = await client.post(
        "/v1/ops/workspace/rollback",
        json={"change_id": record.change_id, "root": str(project)},
    )
    assert unconfirmed.status_code == 409
    assert unconfirmed.json()["error"]["code"] == "confirmation_required"
    assert (project / "app.py").read_text(encoding="utf-8") == "value = 2\n"

    applied = await client.post(
        "/v1/ops/workspace/rollback",
        json={"change_id": record.change_id, "root": str(project), "confirm": True},
    )
    assert applied.status_code == 200, applied.text
    assert (project / "app.py").read_text(encoding="utf-8") == "value = 1\n"
    assert applied.json()["rollback_change_id"]
    updated = store.get(record.change_id, workspace_id=state.auth.default_workspace_id())
    assert updated is not None
    assert updated.rolled_back_at

    events = state.agent_events.list(session_id="agent-session")
    assert any(event["kind"] == "workspace_rollback" for event in events)


@pytest.mark.asyncio
async def test_rollback_blocks_concurrent_modification(
    client: AsyncClient, state: GatewayState, tmp_path: Path
) -> None:
    state.config.auth.enabled = False
    project = tmp_path / "project"
    project.mkdir()
    (project / "app.py").write_text("value = 1\n", encoding="utf-8")
    store = state.workspace_history
    await _agent_apply(state.config, store, project, workspace_id=state.auth.default_workspace_id())
    record = store.list(workspace_id=state.auth.default_workspace_id())[0]

    (project / "app.py").write_text("user edit\n", encoding="utf-8")
    blocked = await client.post(
        "/v1/ops/workspace/rollback",
        json={"change_id": record.change_id, "root": str(project), "confirm": True},
    )
    assert blocked.status_code == 409
    assert blocked.json()["error"]["code"] == "rollback_conflict"
    assert (project / "app.py").read_text(encoding="utf-8") == "user edit\n"


@pytest.mark.asyncio
async def test_history_api_workspace_isolation_rbac_and_csrf(
    client: AsyncClient, state: GatewayState, tmp_path: Path
) -> None:
    signup = await client.post("/v1/ops/auth/signup", json={"email": EMAIL, "password": PASSWORD})
    assert signup.status_code == 200, signup.text
    owner = state.auth.authenticate(EMAIL, PASSWORD)
    assert owner is not None
    state.workspace_history.record(
        workspace_id=owner.workspace_id,
        project_root=str(tmp_path),
        path="owner.py",
        action="write",
        before_exists=False,
        before_content="",
        before_sha256="",
        after_sha256="abc",
        diff="+ owner",
        actor_id=owner.id,
        origin="editor",
    )
    state.workspace_history.record(
        workspace_id="workspace-other",
        project_root=str(tmp_path),
        path="other.py",
        action="write",
        before_exists=False,
        before_content="",
        before_sha256="",
        after_sha256="def",
        diff="+ other",
        actor_id="someone-else",
        origin="editor",
    )

    response = await client.get("/v1/ops/workspace/changes", params={"root": str(tmp_path)})
    assert response.status_code == 200, response.text
    paths = [item["path"] for item in response.json()["changes"]]
    assert paths == ["owner.py"]
    assert response.json()["total"] == 1

    no_csrf = await client.post(
        "/v1/ops/workspace/rollback",
        json={"change_id": "wchg-missing", "root": str(tmp_path), "confirm": True},
    )
    assert no_csrf.status_code == 403

    client.cookies.clear()
    anonymous = await client.get("/v1/ops/workspace/changes")
    assert anonymous.status_code == 401


@pytest.mark.asyncio
async def test_rollback_restores_deleted_file_safely(
    client: AsyncClient, state: GatewayState, tmp_path: Path
) -> None:
    state.config.auth.enabled = False
    project = tmp_path / "project"
    project.mkdir()
    (project / "temp.py").write_text("created\n", encoding="utf-8")
    workspace = Workspace(project)
    change = workspace.remove("temp.py")
    record = state.workspace_history.record(
        workspace_id=state.auth.default_workspace_id(),
        project_root=str(project),
        path=change.path,
        action="delete",
        before_exists=True,
        before_content=change.before_text,
        before_sha256=change.before_sha256,
        after_sha256=change.after_sha256,
        diff=change.diff,
        actor_id=None,
        origin="editor",
    )
    response = await client.post(
        "/v1/ops/workspace/rollback",
        json={"change_id": record.change_id, "root": str(project), "confirm": True},
    )
    assert response.status_code == 200, response.text
    assert (project / "temp.py").read_text(encoding="utf-8") == "created\n"


@pytest.mark.asyncio
async def test_end_to_end_mock_agent_history_diff_preview_and_rollback(
    client: AsyncClient, state: GatewayState, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Full mock workflow: signup -> agent edit -> history -> diff -> preview -> rollback."""
    signup = await client.post("/v1/ops/auth/signup", json={"email": EMAIL, "password": PASSWORD})
    assert signup.status_code == 200, signup.text
    headers = {"x-ops-csrf": str(signup.json()["csrf"])}
    owner = state.auth.authenticate(EMAIL, PASSWORD)
    assert owner is not None

    project = Path(state.config.tasks.workspace_root) / "e2e-demo"
    project.mkdir(parents=True, exist_ok=True)
    target = project / "app.py"
    target.write_text("value = 1\n", encoding="utf-8")

    async def mock_step_runner(ctx: AgentContext, step: PlanStep) -> StepOutcome:
        if step.type != "edit":
            return StepOutcome(summary="mock noop", success=True)
        changes, _outputs, records, pending = execute_actions(
            Workspace(project),
            [{"op": "write_file", "path": "app.py", "content": "value = 42\n"}],
            allow_write=True,
            staged=True,
        )
        return StepOutcome(
            summary="updated app.py via mock provider",
            success=True,
            diff="\n".join(change.diff for change in changes),
            files_touched=[change.path for change in changes],
            data={"actions": records, "pending_actions": pending},
        )

    orig_build = state.build_orchestrator

    def build_with_mock(**kwargs: object) -> Orchestrator:
        orch = orig_build(**kwargs)  # type: ignore[arg-type]
        orch.step_runner = mock_step_runner
        orch.reviewer = ReviewerAgent(require_diff_review=False)
        orch.verifier = None
        return orch

    monkeypatch.setattr(state, "build_orchestrator", build_with_mock)

    run = await client.post(
        "/v1/ops/agents/run",
        headers=headers,
        json={"task": "Update app.py to 42", "project_root": "e2e-demo", "verify": False},
    )
    assert run.status_code == 200, run.text
    session_id = run.json()["session_id"]
    assert target.read_text(encoding="utf-8") == "value = 42\n"

    # 1. History API exposes the agent-applied edit with diff and ownership.
    changes_resp = await client.get(
        "/v1/ops/workspace/changes",
        params={"root": "e2e-demo", "session_id": session_id},
    )
    assert changes_resp.status_code == 200, changes_resp.text
    changes = changes_resp.json()["changes"]
    assert len(changes) == 1
    change = changes[0]
    assert change["origin"] == "agent"
    assert change["path"] == "app.py"
    assert change["session_id"] == session_id
    assert "-value = 1" in change["diff"] and "+value = 42" in change["diff"]

    # 2. Preview shows safe rollback with reverse diff.
    preview_resp = await client.post(
        "/v1/ops/workspace/rollback/preview",
        headers=headers,
        json={"root": "e2e-demo", "change_id": change["change_id"]},
    )
    assert preview_resp.status_code == 200, preview_resp.text
    preview = preview_resp.json()
    assert preview["can_rollback"] is True
    assert preview["reason"] == "unchanged"
    assert "-value = 42" in preview["diff"] and "+value = 1" in preview["diff"]

    # 3. Unconfirmed rollback is refused.
    refused = await client.post(
        "/v1/ops/workspace/rollback",
        headers=headers,
        json={"root": "e2e-demo", "change_id": change["change_id"]},
    )
    assert refused.status_code == 409
    assert refused.json()["error"]["code"] == "confirmation_required"
    assert target.read_text(encoding="utf-8") == "value = 42\n"

    # 4. Confirmed rollback restores the file and logs a persisted event.
    rollback_resp = await client.post(
        "/v1/ops/workspace/rollback",
        headers=headers,
        json={"root": "e2e-demo", "change_id": change["change_id"], "confirm": True},
    )
    assert rollback_resp.status_code == 200, rollback_resp.text
    assert target.read_text(encoding="utf-8") == "value = 1\n"

    events_resp = await client.get(f"/v1/ops/agents/{session_id}/events")
    assert events_resp.status_code == 200, events_resp.text
    kinds = [item["kind"] for item in events_resp.json()["events"]]
    assert "workspace_rollback" in kinds
