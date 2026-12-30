from __future__ import annotations

import sqlite3
from contextlib import closing
from pathlib import Path

import pytest
from httpx import AsyncClient

from ops.agents.base import AgentContext, AgentEvent
from ops.agents.events import AgentEventStore
from ops.agents.orchestrator import StepOutcome
from ops.agents.planner import PlanStep
from ops.config import AppConfig
from ops.gateway.state import GatewayState

PASSWORD = "correct horse battery staple"
EMAIL = "owner@example.com"


def _event(
    kind: str,
    *,
    session_id: str = "session-1",
    step_index: int = 0,
    message: str = "",
    data: dict[str, object] | None = None,
) -> AgentEvent:
    return AgentEvent(
        kind=kind,
        agent="orchestrator",
        session_id=session_id,
        step_index=step_index,
        message=message,
        data=data or {},
    )


def test_event_store_persists_in_emission_order(tmp_path: Path) -> None:
    store = AgentEventStore(tmp_path / "events.db")
    for index in range(4):
        store.record(
            _event(f"step_{index}", step_index=index, message=f"message {index}"),
            workspace_id="workspace-a",
            user_id="user-a",
        )

    events = store.list(session_id="session-1", workspace_id="workspace-a")
    assert [event["kind"] for event in events] == [f"step_{index}" for index in range(4)]
    assert [event["step_index"] for event in events] == [0, 1, 2, 3]
    assert all(event["agent"] == "orchestrator" for event in events)
    assert [event["kind"] for event in store.list(limit=2)] == ["step_2", "step_3"]


def test_event_store_isolates_workspaces_and_sessions(tmp_path: Path) -> None:
    store = AgentEventStore(tmp_path / "events.db")
    store.record(_event("own"), workspace_id="workspace-a", user_id="user-a")
    store.record(_event("other"), workspace_id="workspace-b", user_id="user-b")
    store.record(_event("elsewhere", session_id="session-2"), workspace_id="workspace-a")

    assert [event["kind"] for event in store.list(workspace_id="workspace-a")] == [
        "own",
        "elsewhere",
    ]
    assert [event["kind"] for event in store.list(workspace_id="workspace-b")] == ["other"]
    assert store.list(session_id="session-2", workspace_id="workspace-b") == []
    assert len(store.list(session_id="session-1")) == 2


def test_event_store_redacts_secrets(tmp_path: Path) -> None:
    store = AgentEventStore(tmp_path / "events.db")
    store.record(
        _event(
            "monitor_report",
            message="Authorization: Bearer abcdefghijklmnop",
            data={"api_key": "sk-abcdefghijklmnop", "note": "password=hunter2secret"},
        ),
        workspace_id="workspace-a",
    )
    event = store.list(session_id="session-1", workspace_id="workspace-a")[0]
    assert "[REDACTED]" in event["message"]
    assert "[REDACTED]" in str(event["data"])
    assert "sk-abcdefghijklmnop" not in str(event)
    assert "hunter2secret" not in str(event)


def test_event_store_handles_malformed_and_unserializable_data(tmp_path: Path) -> None:
    path = tmp_path / "events.db"
    store = AgentEventStore(path)
    store.record(
        _event("run_started", data={"targets": {1, 2, 3}}),
        workspace_id="workspace-a",
    )
    assert store.list(workspace_id="workspace-a")[0]["data"]["targets"]

    with closing(sqlite3.connect(path)) as connection:
        connection.execute(
            "INSERT INTO agent_events"
            "(session_id, workspace_id, user_id, kind, agent, step_index, message, data_json) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            ("session-1", "workspace-a", "user-a", "broken", "orchestrator", 0, "", "{oops"),
        )
        connection.commit()
    events = store.list(workspace_id="workspace-a")
    assert events[-1]["kind"] == "broken"
    assert events[-1]["data"] == {}


def test_agent_events_survive_gateway_restart(config: AppConfig) -> None:
    first = GatewayState(config)
    try:
        orchestrator = first.build_orchestrator(workspace_id="workspace-a", user_id="user-a")
        orchestrator.events.emit(
            "run_started", agent="orchestrator", session_id="restart-session", message="started"
        )
        orchestrator.events.emit(
            "run_finished", agent="orchestrator", session_id="restart-session", message="done"
        )
    finally:
        first.close()

    second = GatewayState(config)
    try:
        events = second.agent_events.list(session_id="restart-session", workspace_id="workspace-a")
        assert [event["kind"] for event in events] == ["run_started", "run_finished"]
        other = second.agent_events.list(session_id="restart-session", workspace_id="workspace-b")
        assert other == []
    finally:
        second.close()


def test_agent_event_persistence_failure_does_not_break_emit(config: AppConfig) -> None:
    state = GatewayState(config)
    try:
        state.agent_events.record = lambda *args, **kwargs: (_ for _ in ()).throw(  # type: ignore[method-assign]
            sqlite3.OperationalError("locked")
        )
        orchestrator = state.build_orchestrator(workspace_id="workspace-a")
        event = orchestrator.events.emit(
            "run_started", agent="orchestrator", session_id="failure-session"
        )
        assert event.kind == "run_started"
        assert orchestrator.events.history(session_id="failure-session")
    finally:
        state.close()


@pytest.mark.asyncio
async def test_agent_events_endpoint_is_workspace_scoped(
    client: AsyncClient, state: GatewayState
) -> None:
    signup = await client.post("/v1/ops/auth/signup", json={"email": EMAIL, "password": PASSWORD})
    assert signup.status_code == 200, signup.text
    user = state.auth.authenticate(EMAIL, PASSWORD)
    assert user is not None

    state.agent_events.record(
        _event("own_workspace", message="visible"),
        workspace_id=user.workspace_id,
        user_id=user.id,
    )
    state.agent_events.record(
        _event("other_workspace", message="hidden"),
        workspace_id="workspace-someone-else",
        user_id="user-someone-else",
    )

    response = await client.get("/v1/ops/agents/session-1/events")
    assert response.status_code == 200, response.text
    kinds = [event["kind"] for event in response.json()["events"]]
    assert "own_workspace" in kinds
    assert "other_workspace" not in kinds

    client.cookies.clear()
    unauthenticated = await client.get("/v1/ops/agents/session-1/events")
    assert unauthenticated.status_code == 401


@pytest.mark.asyncio
async def test_gateway_agent_run_events_survive_restart(
    client: AsyncClient,
    state: GatewayState,
    config: AppConfig,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    state.config.auth.enabled = False
    project = tmp_path / "event_project"
    project.mkdir()
    (project / "app.py").write_text("value = 1\n", encoding="utf-8")

    async def noop_runner(ctx: AgentContext, step: PlanStep) -> StepOutcome:
        return StepOutcome(summary="noop", success=True)

    original = state.build_orchestrator

    def patched_build(
        *,
        step_runner: object = None,
        with_verifier: bool = True,
        workspace_id: str | None = None,
        user_id: str | None = None,
        mode: object = "build",
        policy: object = None,
    ):
        return original(
            step_runner=noop_runner,
            with_verifier=False,
            workspace_id=workspace_id,
            user_id=user_id,
            mode=mode,
            policy=policy,
        )

    monkeypatch.setattr(state, "build_orchestrator", patched_build)  # type: ignore[attr-defined]
    response = await client.post(
        "/v1/ops/agents/run",
        json={
            "task": "Record events",
            "project_root": str(project),
            "session_id": "gateway-event-session",
        },
    )
    assert response.status_code == 200, response.text

    fresh = GatewayState(config)
    try:
        events = fresh.agent_events.list(session_id="gateway-event-session")
        kinds = [event["kind"] for event in events]
        assert "run_started" in kinds
        assert kinds[-1] in {"run_finished", "run_blocked"}
        assert all(event["session_id"] == "gateway-event-session" for event in events)
    finally:
        fresh.close()
