from __future__ import annotations

import json
import shutil
import sqlite3
from contextlib import closing
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi import FastAPI
from httpx import AsyncClient

from ops.cli.main import main
from ops.data.ownership import DEFAULT_WORKSPACE_ID
from ops.gateway.state import GatewayState
from ops.paths import resource_path

PASSWORD = "correct horse battery staple"
EMAIL = "admin@example.com"
TARGET_TABLES = {
    "organizations",
    "workspaces",
    "users",
    "memberships",
    "sessions",
    "projects",
    "repositories",
    "conversations",
    "messages",
    "runs",
    "run_steps",
    "checkpoints",
    "approvals",
    "git_changes",
    "test_results",
    "routing_decisions",
    "providers",
    "models",
    "model_capabilities",
    "memories",
    "audit_events",
    "usage_ledger",
}
OWNERSHIP = {"organization_id", "workspace_id", "user_id"}


def _alembic_config(database: Path) -> Config:
    config = Config(str(resource_path("alembic.ini")))
    config.set_main_option("script_location", str(resource_path("migrations")))
    config.attributes["ops_database_url"] = f"sqlite:///{database}"
    return config


def _columns(connection: sqlite3.Connection, table: str) -> set[str]:
    return {str(row[1]) for row in connection.execute(f"PRAGMA table_info({table})")}


def _tables(connection: sqlite3.Connection) -> set[str]:
    return {
        str(row[0])
        for row in connection.execute("SELECT name FROM sqlite_master WHERE type = 'table'")
    }


def test_alembic_upgrade_downgrade_round_trip(tmp_path: Path) -> None:
    database = tmp_path / "ops.db"
    config = _alembic_config(database)
    command.upgrade(config, "head")

    with closing(sqlite3.connect(database)) as connection, connection:
        assert TARGET_TABLES <= _tables(connection)
        assert OWNERSHIP <= _columns(connection, "tasks")
        assert OWNERSHIP <= _columns(connection, "checkpoints")
        connection.execute(
            "INSERT INTO tasks(task_id, text, project_root, status, created_at, "
            "plan_json, steps_json) VALUES (?, ?, ?, ?, ?, ?, ?)",
            ("task-1", "keep me", ".", "ready", "2026-01-01T00:00:00+00:00", "{}", "[]"),
        )

    command.downgrade(config, "base")
    with closing(sqlite3.connect(database)) as connection, connection:
        assert not (TARGET_TABLES - {"checkpoints"}) & _tables(connection)
        assert not OWNERSHIP & _columns(connection, "tasks")
        assert not OWNERSHIP & _columns(connection, "checkpoints")
        assert connection.execute("SELECT text FROM tasks WHERE task_id = 'task-1'").fetchone() == (
            "keep me",
        )

    command.upgrade(config, "head")
    with closing(sqlite3.connect(database)) as connection, connection:
        assert TARGET_TABLES <= _tables(connection)
        assert OWNERSHIP <= _columns(connection, "tasks")


def test_db_cli_upgrade_and_downgrade(tmp_path: Path) -> None:
    database = tmp_path / "ops.db"
    config_file = tmp_path / "config.yaml"
    config_file.write_text(f"storage:\n  sqlite: {database}\n", encoding="utf-8")
    main(["db", "upgrade", "--config", str(config_file)])
    with closing(sqlite3.connect(database)) as connection, connection:
        assert "runs" in _tables(connection)
    main(["db", "downgrade", "--config", str(config_file), "--yes"])
    with closing(sqlite3.connect(database)) as connection, connection:
        assert "runs" not in _tables(connection)


async def _signup(client: AsyncClient) -> str:
    response = await client.post("/v1/ops/auth/signup", json={"email": EMAIL, "password": PASSWORD})
    assert response.status_code == 200, response.text
    return str(response.json()["csrf"])


async def _create_task(client: AsyncClient, csrf: str, text: str) -> str:
    response = await client.post(
        "/v1/ops/tasks",
        headers={"x-ops-csrf": csrf},
        json={"text": text, "project_root": "."},
    )
    assert response.status_code == 200, response.text
    return str(response.json()["task_id"])


async def _signup_user(client: AsyncClient, email: str, password: str) -> str:
    response = await client.post("/v1/ops/auth/signup", json={"email": email, "password": password})
    assert response.status_code == 200, response.text
    return str(response.json()["csrf"])


async def test_api_v1_requires_auth_and_returns_problem_json(client: AsyncClient) -> None:
    status = await client.get("/api/v1/auth/status")
    assert status.status_code == 200
    assert status.json()["signed_in"] is False

    runs = await client.get("/api/v1/runs")
    assert runs.status_code == 401
    assert runs.json()["status"] == 401
    assert runs.json()["type"].endswith("/unauthorized")
    assert runs.json()["trace_id"]

    cursor = await client.get("/api/v1/runs?cursor=not-a-cursor")
    assert cursor.status_code == 401

    await _signup(client)
    invalid = await client.get("/api/v1/runs?cursor=not-a-cursor")
    assert invalid.status_code == 400
    assert invalid.json()["type"].endswith("/invalid_cursor")


async def test_api_v1_contract_pagination_filters_and_ownership(
    client: AsyncClient, app: FastAPI
) -> None:
    csrf = await _signup(client)
    state: GatewayState = app.state.gateway
    workspace_id = state.auth.default_workspace_id()
    assert workspace_id == DEFAULT_WORKSPACE_ID

    ids = [await _create_task(client, csrf, f"task number {index}") for index in range(3)]

    workspaces = await client.get("/api/v1/workspaces")
    assert workspaces.status_code == 200
    assert workspaces.json()["items"][0]["id"] == workspace_id

    projects = await client.get("/api/v1/projects")
    assert projects.status_code == 200
    assert projects.json()["total"] == 1
    assert projects.json()["items"][0]["workspace_id"] == workspace_id

    conversations = await client.get("/api/v1/conversations?q=number%201")
    assert conversations.status_code == 200
    assert conversations.json()["total"] == 1
    assert conversations.json()["items"][0]["id"] == ids[1]

    messages = await client.get(f"/api/v1/conversations/{ids[0]}/messages")
    assert messages.status_code == 200
    assert messages.json()["items"][0]["role"] == "user"

    runs = await client.get("/api/v1/runs?limit=2&sort=created_at&order=desc")
    assert runs.status_code == 200
    body = runs.json()
    assert body["total"] == 3
    assert body["limit"] == 2
    assert len(body["items"]) == 2
    assert all(item["workspace_id"] == workspace_id for item in body["items"])
    assert body["next_cursor"]

    rest = await client.get(f"/api/v1/runs?limit=2&cursor={body['next_cursor']}")
    assert rest.status_code == 200
    assert len(rest.json()["items"]) == 1
    assert rest.json()["next_cursor"] is None

    filtered = await client.get("/api/v1/runs?status=ready")
    assert filtered.json()["total"] == 3
    bad_sort = await client.get("/api/v1/runs?sort=unknown")
    assert bad_sort.status_code == 400
    assert bad_sort.json()["type"].endswith("/invalid_sort")

    run = await client.get(f"/api/v1/runs/{ids[0]}")
    assert run.status_code == 200
    assert run.json()["user_id"] == state.auth.members(workspace_id)[0].id

    cross = await client.get("/api/v1/runs?workspace_id=workspace_other")
    assert cross.status_code == 403
    assert cross.json()["type"].endswith("/forbidden")

    audit = await client.get("/api/v1/audit")
    assert audit.status_code == 200
    assert audit.json()["total"] >= 1

    decision = await client.get("/api/v1/routing-decisions")
    assert decision.status_code == 200
    usage = await client.get("/api/v1/usage")
    assert usage.status_code == 200
    models = await client.get("/api/v1/models")
    assert models.status_code == 200
    providers = await client.get("/api/v1/providers")
    assert providers.status_code == 200
    approvals = await client.get("/api/v1/approvals")
    assert approvals.status_code == 200
    state.checkpoints.save(
        session_id="session-p06",
        run_id="run-p06",
        step_index=0,
        summary="memory scope",
        state="DONE",
        workspace_id=workspace_id,
    )
    memory = await client.get("/api/v1/memory/session-p06")
    assert memory.status_code == 200
    assert len(memory.json()["items"]) == 4


def test_checkpoint_ownership_is_scoped(app: FastAPI) -> None:
    state: GatewayState = app.state.gateway
    checkpoint = state.checkpoints.save(
        session_id="session-p06",
        run_id="run-p06",
        step_index=0,
        summary="owned checkpoint",
        state="DONE",
        user_id="user-p06",
        workspace_id="workspace-p06",
    )
    assert checkpoint.workspace_id == "workspace-p06"
    assert checkpoint.as_dict()["user_id"] == "user-p06"
    assert state.checkpoints.list(workspace_id="workspace-p06") == [checkpoint]
    assert state.checkpoints.list(workspace_id="workspace-other") == []
    assert state.checkpoints.list("session-p06")[0].user_id == "user-p06"


@pytest.mark.asyncio
async def test_legacy_reads_are_workspace_scoped(client: AsyncClient, state: GatewayState) -> None:
    csrf_owner = await _signup(client)
    task_id = await _create_task(client, csrf_owner, "owner task")
    owner_resp = await client.post(
        "/v1/ops/agents/run",
        headers={"x-ops-csrf": csrf_owner},
        json={"task": "owner agent", "session_id": "sess-owner", "project_root": "."},
    )
    assert owner_resp.status_code == 200, owner_resp.text

    owner = state.auth.authenticate(EMAIL, PASSWORD)
    assert owner is not None
    other_ws = state.auth.create_workspace("Other workspace")
    state.auth.create_user("other@example.com", PASSWORD, role="owner", workspace_id=other_ws)
    await client.post("/v1/ops/auth/logout", headers={"x-ops-csrf": csrf_owner})
    login = await client.post(
        "/v1/ops/auth/login", json={"email": "other@example.com", "password": PASSWORD}
    )
    assert login.status_code == 200

    listed = await client.get("/v1/ops/tasks")
    assert listed.status_code == 200
    assert listed.json()["tasks"] == []

    fetched = await client.get(f"/v1/ops/tasks/{task_id}")
    assert fetched.status_code == 404

    checkpoints = await client.get("/v1/ops/checkpoints/sess-owner")
    assert checkpoints.status_code == 200
    assert checkpoints.json()["checkpoints"] == []

    memory = await client.get("/v1/ops/memory/sess-owner")
    assert memory.status_code == 200
    assert memory.json()["files"] == {}


@pytest.mark.asyncio
async def test_legacy_upload_sessions_are_workspace_scoped(
    client: AsyncClient, state: GatewayState
) -> None:
    csrf_owner = await _signup(client)
    uploaded = await client.post(
        "/v1/ops/upload",
        headers={"x-ops-csrf": csrf_owner},
        json={
            "session_id": "sess-upload",
            "files": [{"name": "a.txt", "content_base64": "aGVsbG8="}],
        },
    )
    assert uploaded.status_code == 200
    listed = await client.get("/v1/ops/files")
    assert listed.status_code == 200
    assert "sess-upload" in listed.json()["sessions"]

    await client.post("/v1/ops/auth/logout", headers={"x-ops-csrf": csrf_owner})
    other_ws = state.auth.create_workspace("Other workspace")
    state.auth.create_user("other2@example.com", PASSWORD, role="owner", workspace_id=other_ws)
    login = await client.post(
        "/v1/ops/auth/login", json={"email": "other2@example.com", "password": PASSWORD}
    )
    assert login.status_code == 200

    listed_other = await client.get("/v1/ops/files")
    assert listed_other.status_code == 200
    assert "sess-upload" not in listed_other.json()["sessions"]
    fetched = await client.get("/v1/ops/files/sess-upload")
    assert fetched.status_code == 404
    csrf_other = (await client.get("/v1/ops/auth/session")).json()["csrf"]
    deleted = await client.delete("/v1/ops/files/sess-upload", headers={"x-ops-csrf": csrf_other})
    assert deleted.status_code == 404


def _write_config(tmp_path: Path, database: Path) -> Path:
    config_file = tmp_path / "config.yaml"
    config_file.write_text(f"storage:\n  sqlite: {database}\n", encoding="utf-8")
    return config_file


def test_db_commands_use_ops_database_url_for_sqlite_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    configured = tmp_path / "configured.db"
    override = tmp_path / "override.db"
    config_file = _write_config(tmp_path, configured)
    monkeypatch.setenv("OPS_DATABASE_URL", f"sqlite:///{override.as_posix()}")

    main(["db", "upgrade", "--config", str(config_file)])
    first = capsys.readouterr().out.strip().splitlines()
    assert any('"backup"' in line for line in first) is False
    assert override.exists()
    assert not configured.exists()

    with closing(sqlite3.connect(override)) as connection, connection:
        connection.execute("CREATE TABLE IF NOT EXISTS canary(id INTEGER)")
        connection.execute("INSERT INTO canary(id) VALUES (1)")
        connection.commit()

    main(["db", "backup", "--config", str(config_file)])
    payload = json.loads(capsys.readouterr().out.strip())
    assert payload["database"] == str(override.resolve())
    backup = Path(payload["backup"])
    assert backup.exists()
    assert backup.stat().st_size > 0
    with closing(sqlite3.connect(backup)) as connection, connection:
        assert connection.execute("SELECT id FROM canary").fetchone() == (1,)
    assert not configured.exists()


def test_db_integrity_check_reports_corruption(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    database = tmp_path / "ops.db"
    config_file = _write_config(tmp_path, database)
    monkeypatch.delenv("OPS_DATABASE_URL", raising=False)
    main(["db", "upgrade", "--config", str(config_file)])
    capsys.readouterr()

    main(["db", "integrity-check", "--config", str(config_file)])
    ok = json.loads(capsys.readouterr().out.strip())
    assert ok["ok"] is True
    assert ok["database"] == str(database.resolve())
    assert ok["errors"] == []

    database.write_bytes(b"not-a-sqlite-database")
    with pytest.raises(SystemExit) as exc:
        main(["db", "integrity-check", "--config", str(config_file)])
    assert exc.value.code == 1
    bad = json.loads(capsys.readouterr().out.strip())
    assert bad["ok"] is False
    assert bad["errors"]


def test_db_restore_requires_yes_and_verifies_backup(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    database = tmp_path / "ops.db"
    config_file = _write_config(tmp_path, database)
    monkeypatch.delenv("OPS_DATABASE_URL", raising=False)
    main(["db", "upgrade", "--config", str(config_file)])
    capsys.readouterr()

    backup = tmp_path / "backup.db"
    shutil.copy2(database, backup)

    with pytest.raises(SystemExit, match="--yes"):
        main(["db", "restore", str(backup), "--config", str(config_file)])

    missing = tmp_path / "missing.db"
    with pytest.raises(SystemExit, match="backup not found"):
        main(["db", "restore", str(missing), "--config", str(config_file), "--yes"])

    empty = tmp_path / "empty.db"
    empty.write_bytes(b"")
    with pytest.raises(SystemExit, match="backup is empty"):
        main(["db", "restore", str(empty), "--config", str(config_file), "--yes"])

    corrupt = tmp_path / "corrupt.db"
    corrupt.write_bytes(b"corrupt")
    with pytest.raises(SystemExit, match="backup integrity check failed"):
        main(["db", "restore", str(corrupt), "--config", str(config_file), "--yes"])


def test_db_restore_replaces_database_and_preserves_sidecars(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    database = tmp_path / "ops.db"
    config_file = _write_config(tmp_path, database)
    monkeypatch.delenv("OPS_DATABASE_URL", raising=False)
    main(["db", "upgrade", "--config", str(config_file)])
    capsys.readouterr()

    with closing(sqlite3.connect(database)) as connection, connection:
        connection.execute("PRAGMA journal_mode=WAL")
        connection.execute("CREATE TABLE IF NOT EXISTS canary(id INTEGER)")
        connection.execute("INSERT INTO canary(id) VALUES (1)")
        connection.commit()
    backup = tmp_path / "good.db"
    shutil.copy2(database, backup)
    for suffix in ("-wal", "-shm"):
        sidecar = Path(f"{database}{suffix}")
        if sidecar.exists():
            shutil.copy2(sidecar, Path(f"{backup}{suffix}"))

    with closing(sqlite3.connect(database)) as connection, connection:
        connection.execute("INSERT INTO canary(id) VALUES (2)")
        connection.commit()
    backup_wal = Path(f"{backup}-wal")
    backup_shm = Path(f"{backup}-shm")
    had_backup_wal = backup_wal.exists()
    had_backup_shm = backup_shm.exists()

    main(["db", "restore", str(backup), "--config", str(config_file), "--yes"])
    payload = json.loads(capsys.readouterr().out.strip())
    assert payload["database"] == str(database.resolve())
    assert payload["restored_from"] == str(backup)
    safety = Path(payload["safety_backup"])
    assert safety.exists()
    assert safety.stat().st_size > 0
    with closing(sqlite3.connect(safety)) as connection, connection:
        assert connection.execute("SELECT COUNT(*) FROM canary").fetchone() == (2,)
    with closing(sqlite3.connect(database)) as connection, connection:
        assert connection.execute("SELECT COUNT(*) FROM canary").fetchone() == (1,)
    assert backup_wal.exists() == had_backup_wal
    assert backup_shm.exists() == had_backup_shm
    if had_backup_wal:
        assert Path(f"{database}-wal").exists()
    else:
        assert not Path(f"{database}-wal").exists()


def test_db_restore_rejects_non_sqlite_target(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    config_file = _write_config(tmp_path, tmp_path / "configured.db")
    monkeypatch.setenv("OPS_DATABASE_URL", "postgresql://user:pass@example/db")
    backup = tmp_path / "backup.db"
    backup.write_bytes(b"x")
    with pytest.raises(SystemExit, match="SQLite databases only"):
        main(["db", "restore", str(backup), "--config", str(config_file), "--yes"])


def test_decision_log_workspace_filters_and_legacy_visibility(tmp_path: Path) -> None:
    from ops.router.classifier import Classification, TaskType
    from ops.router.explain import DecisionLog

    log = DecisionLog(tmp_path / "explain.jsonl")
    base = dict(
        requested_model="auto",
        classification=Classification(task_type=TaskType.OTHER, confidence=1.0, reasons=("r",)),
        candidates=[],
        selected=None,
        reason="r",
    )
    log.record(request_id="r1", session_id="s1", **base)
    log.record(request_id="r2", session_id="s1", workspace_id="workspace_default", **base)
    log.record(request_id="r3", session_id="s2", workspace_id="workspace_other", **base)

    assert [e["request_id"] for e in log.all(workspace_id="workspace_default")] == ["r1", "r2"]
    assert [e["request_id"] for e in log.latest(count=10, workspace_id="workspace_default")] == [
        "r2",
        "r1",
    ]
    assert [e["request_id"] for e in log.session("s1", workspace_id="workspace_default")] == [
        "r1",
        "r2",
    ]
    assert [e["request_id"] for e in log.request("r1", workspace_id="workspace_default")] == ["r1"]
    assert [e["request_id"] for e in log.all(workspace_id="workspace_other")] == ["r3"]
    assert [e["request_id"] for e in log.session("s2", workspace_id="workspace_other")] == ["r3"]
    assert [e["request_id"] for e in log.request("r3", workspace_id="workspace_other")] == ["r3"]
    assert [e["request_id"] for e in log.all()] == ["r1", "r2", "r3"]


def test_cost_gate_snapshot_filters_consents_by_workspace_prefix(tmp_path: Path) -> None:
    from ops.gate.cost_gate import CostGate

    gate = CostGate("ask_before_paid", store_path=tmp_path / "gate.json", clock=lambda: 100.0)
    gate.grant_consent("sess", workspace_id="workspace_a")
    gate.grant_consent("sess", workspace_id="workspace_b")
    gate.grant_consent("legacy")

    a = gate.snapshot(now=100.0, workspace_id="workspace_a")
    b = gate.snapshot(now=100.0, workspace_id="workspace_b")
    all_items = gate.snapshot(now=100.0)

    assert [c["session_id"] for c in a["consents"]] == ["sess"]
    assert [c["session_id"] for c in b["consents"]] == ["sess"]
    assert len(all_items["consents"]) == 3


def test_task_service_workspace_root_isolation_and_default_guard(tmp_path: Path) -> None:
    from ops.config import default_config
    from ops.tasks.api import TaskCreate, TaskService

    config = default_config(mock=True)
    config = config.model_copy(
        update={
            "storage": config.storage.model_copy(
                update={"sqlite": str(tmp_path / "ops.db"), "index": str(tmp_path / "index.sqlite")}
            ),
            "tasks": config.tasks.model_copy(update={"workspace_root": str(tmp_path / "ws")}),
            "uploads": config.uploads.model_copy(update={"dir": str(tmp_path / "uploads")}),
        }
    )
    (tmp_path / "ws").mkdir(parents=True)
    service = TaskService(config)

    outside = tmp_path / "outside"
    outside.mkdir()
    with pytest.raises(ValueError, match="outside workspace"):
        service.resolve_project_root(str(outside), workspace_id="workspace_a")

    resolved = service.resolve_project_root("project", workspace_id="workspace_a")
    assert resolved == (tmp_path / "ws" / "workspace_a" / "project").resolve()
    assert resolved.exists()

    (tmp_path / "ws" / "workspace_other").mkdir()
    with pytest.raises(ValueError, match="outside workspace"):
        service.resolve_project_root("workspace_other/project")

    task = service.submit(
        TaskCreate(text="hello", project_root="project"),
        workspace_id="workspace_a",
    )
    assert task.project_root == str(resolved)


async def test_gate_and_report_views_are_workspace_scoped(
    client: AsyncClient, app: FastAPI
) -> None:
    csrf = await _signup(client)
    state: GatewayState = app.state.gateway
    state.cost_gate.set_mode("ask_before_paid")
    state.cost_gate.grant_consent("owner-session", workspace_id=DEFAULT_WORKSPACE_ID)
    assert "owner-session" in {
        item["session_id"]
        for item in (await client.get("/v1/ops/status")).json()["gate"]["consents"]
    }

    blue_workspace = state.auth.create_workspace("Blue team")
    state.auth.create_user("blue@example.com", PASSWORD, role="owner", workspace_id=blue_workspace)
    await client.post("/v1/ops/auth/logout", headers={"x-ops-csrf": csrf}, json={})
    login = await client.post(
        "/v1/ops/auth/login",
        json={"email": "blue@example.com", "password": PASSWORD},
    )
    assert login.status_code == 200

    status = await client.get("/v1/ops/status")
    assert "owner-session" not in {item["session_id"] for item in status.json()["gate"]["consents"]}
    settings = await client.get("/v1/ops/studio/settings")
    assert "owner-session" not in {
        item["session_id"] for item in settings.json()["gate"]["consents"]
    }
    reports = await client.get("/v1/ops/studio/reports")
    assert reports.status_code == 200
    assert "owner-session" not in {
        item["session_id"] for item in reports.json()["gate"]["consents"]
    }
