from __future__ import annotations

import json
from pathlib import Path

import pytest
from httpx import AsyncClient

from ops.agents.base import (
    AgentBudget,
    AgentContext,
    CancellationToken,
    ModelAnswer,
    Permission,
    PermissionSet,
)
from ops.agents.coding import CodingStepRunner, parse_actions
from ops.agents.planner import PlanStep
from ops.agents.workspace import Workspace, WorkspaceConflictError, WorkspaceError
from ops.config import AppConfig

PASSWORD = "correct horse battery staple"
EMAIL = "admin@example.com"
STEP = PlanStep("step-1", "Edit the file", "edit", 400, 30.0, "low")


def _ctx(root: Path, *, write: bool = True) -> AgentContext:
    permissions = (
        PermissionSet.of(Permission.READ_FILES, Permission.WRITE_FILES)
        if write
        else PermissionSet.of(Permission.READ_FILES)
    )
    return AgentContext(
        session_id="session-test",
        task="Add a greeting",
        project_root=root,
        permissions=permissions,
        budget=AgentBudget(4096, 10.0, 1),
        cancellation=CancellationToken(),
    )


def _call(text: str) -> object:
    async def call(prompt: object) -> ModelAnswer:
        return ModelAnswer(text=text, provider="mock", model="mock/strong", tokens=12)

    return call


def test_workspace_reads_writes_and_diffs(tmp_path: Path) -> None:
    root = tmp_path / "project"
    root.mkdir()
    (root / "app.py").write_text("print('hi')\n", encoding="utf-8")
    workspace = Workspace(root)

    listing = workspace.tree(".", depth=2)
    assert any(entry.path == "app.py" for entry in listing)

    before = workspace.read("app.py")
    assert before["content"] == "print('hi')\n"

    change = workspace.write("app.py", "print('hello')\n")
    assert change.action == "write"
    assert "-print('hi')" in change.diff
    assert "+print('hello')" in change.diff
    assert workspace.read("app.py")["content"] == "print('hello')\n"

    replaced = workspace.replace("app.py", "hello", "world")
    assert "world" in workspace.read("app.py")["content"]
    assert replaced.before_sha256 != replaced.after_sha256

    hits = workspace.search("world", ".")
    assert hits and hits[0].path == "app.py"


def test_workspace_replace_honours_expected_hash(tmp_path: Path) -> None:
    root = tmp_path / "project"
    root.mkdir()
    (root / "app.py").write_text("value = 1\n", encoding="utf-8")
    workspace = Workspace(root)
    _, expected = workspace.sha256("app.py")

    change = workspace.replace("app.py", "value = 1", "value = 2", expected_sha256=expected)
    assert change.before_sha256 == expected
    assert workspace.read("app.py")["content"] == "value = 2\n"

    _, updated = workspace.sha256("app.py")
    next_change = workspace.replace("app.py", "value = 2", "value = 3", expected_sha256=updated)
    assert next_change.before_sha256 == updated
    assert workspace.read("app.py")["content"] == "value = 3\n"


def test_workspace_replace_rejects_stale_hash(tmp_path: Path) -> None:
    root = tmp_path / "project"
    root.mkdir()
    (root / "app.py").write_text("value = 1\n", encoding="utf-8")
    workspace = Workspace(root)
    _, expected = workspace.sha256("app.py")

    with pytest.raises(WorkspaceConflictError) as raised:
        workspace.replace("app.py", "value = 1", "value = 2", expected_sha256="0" * 64)
    assert raised.value.expected_sha256 == "0" * 64
    assert raised.value.current_sha256 == expected
    assert raised.value.current_exists is True
    assert workspace.read("app.py")["content"] == "value = 1\n"


def test_workspace_replace_detects_concurrent_change(tmp_path: Path) -> None:
    root = tmp_path / "project"
    root.mkdir()
    target = root / "app.py"
    target.write_text("value = 1\n", encoding="utf-8")
    workspace = Workspace(root)
    _, expected = workspace.sha256("app.py")

    preview = workspace.preview_replace(
        "app.py", "value = 1", "value = 2", expected_sha256=expected
    )
    assert preview.after_sha256 != expected

    target.write_text("value = 9\n", encoding="utf-8")
    with pytest.raises(WorkspaceConflictError):
        workspace.replace("app.py", "value = 1", "value = 2", expected_sha256=expected)
    assert target.read_text(encoding="utf-8") == "value = 9\n"


def test_workspace_replace_missing_file(tmp_path: Path) -> None:
    root = tmp_path / "project"
    root.mkdir()
    workspace = Workspace(root)
    with pytest.raises(WorkspaceError, match="does not exist"):
        workspace.replace("missing.py", "old", "new", expected_sha256="0" * 64)
    with pytest.raises(WorkspaceError, match="does not exist"):
        workspace.replace("missing.py", "old", "new")


def test_workspace_replace_hash_shape_is_validated(tmp_path: Path) -> None:
    root = tmp_path / "project"
    root.mkdir()
    (root / "app.py").write_text("value = 1\n", encoding="utf-8")
    workspace = Workspace(root)
    with pytest.raises(WorkspaceError, match="64-character"):
        workspace.replace("app.py", "value = 1", "value = 2", expected_sha256="abc")


@pytest.mark.asyncio
async def test_coding_runner_reports_replace_conflict(tmp_path: Path) -> None:
    root = tmp_path / "project"
    root.mkdir()
    (root / "app.py").write_text("value = 1\n", encoding="utf-8")
    answer = json.dumps(
        {
            "summary": "Stale edit",
            "actions": [
                {
                    "op": "replace_in_file",
                    "path": "app.py",
                    "old": "value = 1",
                    "new": "value = 2",
                    "expected_sha256": "0" * 64,
                }
            ],
        }
    )
    runner = CodingStepRunner(_call(answer))
    outcome = await runner(_ctx(root), STEP)

    assert outcome.files_touched == []
    assert (root / "app.py").read_text(encoding="utf-8") == "value = 1\n"
    assert any("changed since it was read" in item for item in outcome.tool_outputs)


def test_workspace_rejects_escapes_and_secrets(tmp_path: Path) -> None:
    root = tmp_path / "project"
    root.mkdir()
    (tmp_path / "outside.txt").write_text("nope", encoding="utf-8")
    (root / ".env").write_text("SECRET=1", encoding="utf-8")
    workspace = Workspace(root)

    for path in ("../outside.txt", "/etc/passwd", "~/secret"):
        with pytest.raises(WorkspaceError):
            workspace.read(path)
    with pytest.raises(WorkspaceError):
        workspace.write("../escape.txt", "x")
    with pytest.raises(WorkspaceError):
        workspace.read(".env")
    with pytest.raises(WorkspaceError):
        workspace.write(".env", "SECRET=2")


def test_workspace_rejects_unscoped_relative_writes(tmp_path: Path) -> None:
    root = tmp_path / "project"
    root.mkdir()
    workspace = Workspace(root)
    with pytest.raises(WorkspaceError):
        workspace.write("nested/../escape.txt", "x")


@pytest.mark.asyncio
async def test_coding_runner_applies_json_actions(tmp_path: Path) -> None:
    root = tmp_path / "project"
    root.mkdir()
    (root / "app.py").write_text("value = 1\n", encoding="utf-8")
    answer = json.dumps(
        {
            "summary": "Bump the value",
            "actions": [
                {"op": "read_file", "path": "app.py"},
                {"op": "replace_in_file", "path": "app.py", "old": "value = 1", "new": "value = 2"},
                {"op": "write_file", "path": "notes/todo.md", "content": "- ship it\n"},
            ],
        }
    )
    runner = CodingStepRunner(_call(answer))
    outcome = await runner(_ctx(root), STEP)

    assert outcome.success
    assert outcome.summary == "Bump the value"
    assert set(outcome.files_touched) == {"app.py", "notes/todo.md"}
    assert "value = 2" in (root / "app.py").read_text(encoding="utf-8")
    assert (root / "notes/todo.md").read_text(encoding="utf-8") == "- ship it\n"
    assert "+value = 2" in outcome.diff
    assert any("read_file app.py" in item for item in outcome.tool_outputs)


@pytest.mark.asyncio
async def test_coding_runner_blocks_writes_without_permission(tmp_path: Path) -> None:
    root = tmp_path / "project"
    root.mkdir()
    (root / "app.py").write_text("value = 1\n", encoding="utf-8")
    answer = json.dumps(
        {"summary": "Try", "actions": [{"op": "write_file", "path": "app.py", "content": "x"}]}
    )
    runner = CodingStepRunner(_call(answer))
    outcome = await runner(_ctx(root, write=False), STEP)

    assert outcome.files_touched == []
    assert (root / "app.py").read_text(encoding="utf-8") == "value = 1\n"
    assert any("write permission" in item for item in outcome.tool_outputs)


@pytest.mark.asyncio
async def test_coding_runner_rejects_traversal_actions(tmp_path: Path) -> None:
    root = tmp_path / "project"
    root.mkdir()
    answer = json.dumps(
        {
            "summary": "Escape",
            "actions": [{"op": "write_file", "path": "../escape.txt", "content": "x"}],
        }
    )
    runner = CodingStepRunner(_call(answer))
    outcome = await runner(_ctx(root), STEP)

    assert outcome.files_touched == []
    assert not (tmp_path / "escape.txt").exists()
    assert any("error" in item for item in outcome.tool_outputs)


def test_parse_actions_handles_prose_and_fences() -> None:
    assert parse_actions("not json") is None
    fenced = '```json\n{"actions": [{"op": "read_file", "path": "a.py"}]}\n```'
    assert parse_actions(fenced) == [{"op": "read_file", "path": "a.py"}]


@pytest.mark.asyncio
async def test_workspace_api_roundtrip(client: AsyncClient, config: AppConfig) -> None:
    project = Path(config.tasks.workspace_root) / "demo"
    project.mkdir(parents=True, exist_ok=True)
    (project / "main.py").write_text("print('one')\n", encoding="utf-8")

    signup = await client.post("/v1/ops/auth/signup", json={"email": EMAIL, "password": PASSWORD})
    csrf = signup.json()["csrf"]
    headers = {"x-ops-csrf": csrf}

    tree = await client.get("/v1/ops/workspace/tree", params={"root": "demo"})
    assert tree.status_code == 200, tree.text
    assert any(entry["path"] == "main.py" for entry in tree.json()["entries"])

    read = await client.get("/v1/ops/workspace/file", params={"root": "demo", "path": "main.py"})
    assert read.status_code == 200
    assert read.json()["content"] == "print('one')\n"

    written = await client.put(
        "/v1/ops/workspace/file",
        headers=headers,
        json={"root": "demo", "path": "main.py", "content": "print('two')\n"},
    )
    assert written.status_code == 200, written.text
    assert "+print('two')" in written.json()["diff"]

    missing_csrf = await client.put(
        "/v1/ops/workspace/file",
        json={"root": "demo", "path": "main.py", "content": "x"},
    )
    assert missing_csrf.status_code == 403

    escaped = await client.get(
        "/v1/ops/workspace/file", params={"root": "demo", "path": "../secrets"}
    )
    assert escaped.status_code == 400

    client.cookies.clear()
    unauthenticated = await client.get("/v1/ops/workspace/tree", params={"root": "demo"})
    assert unauthenticated.status_code == 401
