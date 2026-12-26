from __future__ import annotations

import base64
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from fastapi import FastAPI
from httpx import AsyncClient

from ops.agents.git_tools import GitError, GitWorkspace, validate_clone_url
from ops.agents.workspace import Workspace, WorkspaceError
from ops.config import AppConfig
from ops.gateway.state import GatewayState
from ops.project.profile import detect_project

PASSWORD = "correct horse battery staple"
EMAIL = "admin@example.com"


def _git(cwd: Path, *args: str) -> str:
    env = {
        **os.environ,
        "GIT_TERMINAL_PROMPT": "0",
        "GIT_AUTHOR_NAME": "Ops Test",
        "GIT_AUTHOR_EMAIL": "ops@example.test",
        "GIT_COMMITTER_NAME": "Ops Test",
        "GIT_COMMITTER_EMAIL": "ops@example.test",
        "LC_ALL": "C",
    }
    completed = subprocess.run(
        ["git", *args],
        cwd=cwd,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        check=False,
    )
    if completed.returncode != 0:
        raise AssertionError(completed.stdout)
    return completed.stdout.strip()


def _init_repo(root: Path, *, feature: bool = False) -> None:
    root.mkdir(parents=True, exist_ok=True)
    _git(root, "init", "-b", "main")
    _git(root, "config", "user.name", "Ops Test")
    _git(root, "config", "user.email", "ops@example.test")
    (root / "app.py").write_text("value = 1\n", encoding="utf-8")
    _git(root, "add", "app.py")
    _git(root, "commit", "-m", "initial")
    if feature:
        _git(root, "checkout", "-b", "feature")
        (root / "feature.txt").write_text("feature branch\n", encoding="utf-8")
        _git(root, "add", "feature.txt")
        _git(root, "commit", "-m", "feature")
        _git(root, "checkout", "main")


async def _csrf(client: AsyncClient) -> str:
    response = await client.post("/v1/ops/auth/signup", json={"email": EMAIL, "password": PASSWORD})
    assert response.status_code == 200, response.text
    return str(response.json()["csrf"])


def test_project_profile_detects_frameworks_and_ignore_files(tmp_path: Path) -> None:
    (tmp_path / "pyproject.toml").write_text(
        "[project]\nname = 'api'\ndependencies = ['fastapi>=0.1', 'pydantic']\n"
        "[tool.pytest.ini_options]\n",
        encoding="utf-8",
    )
    (tmp_path / "package.json").write_text(
        '{"name":"web","dependencies":{"react":"^19.0.0","vite":"^8.0.0"}}',
        encoding="utf-8",
    )
    (tmp_path / ".gitignore").write_text("dist/\n*.log\n", encoding="utf-8")
    profile = detect_project(tmp_path)
    assert {"python", "javascript"} <= set(profile.languages)
    assert {"fastapi", "pytest", "react", "vite"} <= set(profile.frameworks)
    assert ".gitignore" in profile.ignore_files


def test_workspace_respects_ignore_files_and_rejects_binary(tmp_path: Path) -> None:
    root = tmp_path / "project"
    root.mkdir()
    (root / ".gitignore").write_text("ignored.txt\nignored-dir/\n", encoding="utf-8")
    (root / "keep.py").write_text("print('keep')\n", encoding="utf-8")
    (root / "ignored.txt").write_text("needle ignored\n", encoding="utf-8")
    (root / "ignored-dir").mkdir()
    (root / "ignored-dir" / "inside.py").write_text("needle inside\n", encoding="utf-8")
    workspace = Workspace(root)

    names = {entry.path for entry in workspace.tree(".", depth=3)}
    assert "keep.py" in names
    assert "ignored.txt" not in names
    assert "ignored-dir/" not in names
    assert [hit.path for hit in workspace.search("needle")] == []

    with pytest.raises(WorkspaceError):
        workspace.write("image.png", "not really an image")
    with pytest.raises(WorkspaceError):
        workspace.write("bad.txt", "a\x00b")
    (root / "blob.dat").write_bytes(b"binary\x00content")
    with pytest.raises(WorkspaceError):
        workspace.write("blob.dat", "replacement")


async def test_project_open_and_ignored_tree(client: AsyncClient, config: AppConfig) -> None:
    csrf = await _csrf(client)
    project = Path(config.tasks.workspace_root) / "demo"
    project.mkdir()
    (project / "package.json").write_text(
        (
            '{"name":"demo","dependencies":{"react":"^19.0.0"},'
            '"devDependencies":{"typescript":"^5.0.0"}}'
        ),
        encoding="utf-8",
    )
    (project / ".gitignore").write_text("hidden.txt\n", encoding="utf-8")
    (project / "hidden.txt").write_text("skip me\n", encoding="utf-8")
    (project / "main.ts").write_text("export const x = 1;\n", encoding="utf-8")

    opened = await client.get("/v1/ops/workspace/project", params={"root": "demo"})
    assert opened.status_code == 200, opened.text
    body = opened.json()
    assert body["valid"] is True
    assert "react" in body["frameworks"]
    assert "typescript" in body["languages"]
    assert ".gitignore" in body["ignore_files"]

    tree = await client.get("/v1/ops/workspace/tree", params={"root": "demo"})
    assert tree.status_code == 200
    assert any(entry["path"] == "main.ts" for entry in tree.json()["entries"])
    assert not any(entry["path"] == "hidden.txt" for entry in tree.json()["entries"])
    assert csrf


async def test_save_history_rollback_and_audit(client: AsyncClient, config: AppConfig) -> None:
    csrf = await _csrf(client)
    headers = {"x-ops-csrf": csrf}
    project = Path(config.tasks.workspace_root) / "demo"
    project.mkdir()
    target = project / "main.py"
    target.write_text("value = 1\n", encoding="utf-8")

    saved = await client.put(
        "/v1/ops/workspace/file",
        headers=headers,
        json={"root": "demo", "path": "main.py", "content": "value = 2\n"},
    )
    assert saved.status_code == 200, saved.text
    change_id = saved.json()["change_id"]
    assert saved.json()["before_exists"] is True

    changes = await client.get("/v1/ops/workspace/changes", params={"root": "demo"})
    assert changes.status_code == 200
    assert any(item["change_id"] == change_id for item in changes.json()["changes"])

    unconfirmed = await client.post(
        "/v1/ops/workspace/rollback",
        headers=headers,
        json={"root": "demo", "change_id": change_id},
    )
    assert unconfirmed.status_code == 409, unconfirmed.text
    assert unconfirmed.json()["error"]["code"] == "confirmation_required"
    assert target.read_text(encoding="utf-8") == "value = 2\n"

    rolled = await client.post(
        "/v1/ops/workspace/rollback",
        headers=headers,
        json={"root": "demo", "change_id": change_id, "confirm": True},
    )
    assert rolled.status_code == 200, rolled.text
    assert target.read_text(encoding="utf-8") == "value = 1\n"
    assert rolled.json()["rolled_back"] is True
    assert rolled.json()["current"]["action"] == "write"

    state: GatewayState = client._transport.app.state.gateway  # type: ignore[attr-defined]
    workspace_id = state.auth.default_workspace_id()
    actions = [event["action"] for event in state.auth.audit_events(workspace_id)]
    assert "workspace.rollback" in actions

    again = await client.post(
        "/v1/ops/workspace/rollback",
        headers=headers,
        json={"root": "demo", "change_id": change_id, "confirm": True},
    )
    assert again.status_code == 409
    assert again.json()["error"]["code"] == "already_rolled_back"

    created = await client.put(
        "/v1/ops/workspace/file",
        headers=headers,
        json={"root": "demo", "path": "new.txt", "content": "new file\n"},
    )
    assert created.status_code == 200
    assert created.json()["before_exists"] is False
    removed = await client.post(
        "/v1/ops/workspace/rollback",
        headers=headers,
        json={"root": "demo", "change_id": created.json()["change_id"], "confirm": True},
    )
    assert removed.status_code == 200
    assert not (project / "new.txt").exists()

    second = await client.put(
        "/v1/ops/workspace/file",
        headers=headers,
        json={"root": "demo", "path": "main.py", "content": "value = 3\n"},
    )
    target.write_text("manual edit\n", encoding="utf-8")
    conflict = await client.post(
        "/v1/ops/workspace/rollback",
        headers=headers,
        json={"root": "demo", "change_id": second.json()["change_id"], "confirm": True},
    )
    assert conflict.status_code == 409
    assert conflict.json()["error"]["code"] == "rollback_conflict"


async def test_terminal_allowlist_timeout_cap_and_audit(
    client: AsyncClient, app: FastAPI, config: AppConfig
) -> None:
    csrf = await _csrf(client)
    headers = {"x-ops-csrf": csrf}
    state: GatewayState = app.state.gateway  # type: ignore[attr-defined]
    state.config.verifier.allowed_commands = [sys.executable]
    project = Path(config.tasks.workspace_root) / "demo"
    project.mkdir()
    (project / "ok.py").write_text("print('1 passed in 0.01s')\n", encoding="utf-8")
    (project / "slow.py").write_text("import time\ntime.sleep(2)\n", encoding="utf-8")
    (project / "loud.py").write_text("print('x' * 1000)\n", encoding="utf-8")

    passed = await client.post(
        "/v1/ops/workspace/terminal",
        headers=headers,
        json={"root": "demo", "command": f"{sys.executable} ok.py"},
    )
    assert passed.status_code == 200, passed.text
    assert passed.json()["passed"] is True
    assert passed.json()["exit_code"] == 0

    shell = await client.post(
        "/v1/ops/workspace/terminal",
        headers=headers,
        json={"root": "demo", "command": f"{sys.executable} ok.py && echo pwned"},
    )
    assert shell.status_code == 200
    assert shell.json()["passed"] is False
    assert "metacharacters" in " ".join(shell.json()["errors"])

    blocked = await client.post(
        "/v1/ops/workspace/terminal",
        headers=headers,
        json={"root": "demo", "command": "definitely_not_allowed --version"},
    )
    assert blocked.status_code == 200
    assert blocked.json()["passed"] is False
    assert any("not allow-listed" in error for error in blocked.json()["errors"])

    state.verifier.config.timeout_seconds = 0.2
    timed = await client.post(
        "/v1/ops/workspace/terminal",
        headers=headers,
        json={"root": "demo", "command": f"{sys.executable} slow.py"},
    )
    assert timed.status_code == 200
    assert timed.json()["timed_out"] is True
    assert timed.json()["passed"] is False

    state.verifier.config.timeout_seconds = 5.0
    state.verifier.config.max_output_chars = 80
    capped = await client.post(
        "/v1/ops/workspace/terminal",
        headers=headers,
        json={"root": "demo", "command": f"{sys.executable} loud.py"},
    )
    assert capped.status_code == 200
    assert len(capped.json()["raw_tail"]) <= 80

    workspace_id = state.auth.default_workspace_id()
    events = [
        event
        for event in state.auth.audit_events(workspace_id)
        if event["action"] == "workspace.command"
    ]
    assert len(events) >= 5
    assert any(event["metadata"].get("timed_out") is True for event in events)


async def test_git_status_diff_stage_commit_and_path_guards(
    client: AsyncClient, config: AppConfig
) -> None:
    if shutil.which("git") is None:
        pytest.skip("git is unavailable")
    csrf = await _csrf(client)
    headers = {"x-ops-csrf": csrf}
    project = Path(config.tasks.workspace_root) / "repo"
    _init_repo(project)
    (project / "app.py").write_text("value = 2\n", encoding="utf-8")
    (project / "new.txt").write_text("new\n", encoding="utf-8")
    (project / ".env").write_text("SECRET=1\n", encoding="utf-8")

    status = await client.get("/v1/ops/workspace/git/status", params={"root": "repo"})
    assert status.status_code == 200, status.text
    body = status.json()
    assert body["repository"] is True
    assert body["branch"] == "main"
    assert {item["path"] for item in body["changes"]} >= {"app.py", "new.txt"}

    unstaged = await client.get(
        "/v1/ops/workspace/git/diff", params={"root": "repo", "path": "app.py"}
    )
    assert unstaged.status_code == 200
    assert "-value = 1" in unstaged.json()["diff"]
    assert "+value = 2" in unstaged.json()["diff"]

    secret = await client.post(
        "/v1/ops/workspace/git/stage",
        headers=headers,
        json={"root": "repo", "paths": [".env"]},
    )
    assert secret.status_code == 400
    assert "secret" in secret.json()["error"]["message"]

    traversal = await client.post(
        "/v1/ops/workspace/git/stage",
        headers=headers,
        json={"root": "repo", "paths": ["../outside.txt"]},
    )
    assert traversal.status_code == 400

    staged = await client.post(
        "/v1/ops/workspace/git/stage",
        headers=headers,
        json={"root": "repo", "paths": ["app.py", "new.txt"]},
    )
    assert staged.status_code == 200, staged.text
    by_path = {item["path"]: item for item in staged.json()["changes"]}
    assert by_path["app.py"]["staged"] is True
    assert by_path["new.txt"]["staged"] is True

    staged_diff = await client.get(
        "/v1/ops/workspace/git/diff",
        params={"root": "repo", "path": "app.py", "staged": "true"},
    )
    assert "+value = 2" in staged_diff.json()["diff"]

    (project / ".env").unlink()
    commit = await client.post(
        "/v1/ops/workspace/git/commit",
        headers=headers,
        json={"root": "repo", "message": "update app"},
    )
    assert commit.status_code == 200, commit.text
    assert commit.json()["committed"] is True
    assert commit.json()["status"]["clean"] is True


async def test_git_destructive_operation_requires_approval(
    client: AsyncClient, app: FastAPI, config: AppConfig
) -> None:
    if shutil.which("git") is None:
        pytest.skip("git is unavailable")
    csrf = await _csrf(client)
    headers = {"x-ops-csrf": csrf}
    project = Path(config.tasks.workspace_root) / "repo"
    _init_repo(project)
    (project / "app.py").write_text("dirty change\n", encoding="utf-8")

    requested = await client.post(
        "/v1/ops/workspace/git/operation",
        headers=headers,
        json={"root": "repo", "operation": "reset"},
    )
    assert requested.status_code == 200, requested.text
    body = requested.json()
    assert body["executed"] is False
    assert body["approval_required"] is True
    approval_id = body["approval"]["id"]
    assert (project / "app.py").read_text(encoding="utf-8") == "dirty change\n"

    pending_attempt = await client.post(
        "/v1/ops/workspace/git/operation",
        headers=headers,
        json={"root": "repo", "operation": "reset", "approval_id": approval_id},
    )
    assert pending_attempt.status_code == 409
    assert pending_attempt.json()["error"]["code"] == "approval_not_approved"

    state: GatewayState = app.state.gateway  # type: ignore[attr-defined]
    state.approvals.decide(
        approval_id,
        "approve",
        actor="dev@example.com",
        workspace_id=state.auth.default_workspace_id(),
    )
    executed = await client.post(
        "/v1/ops/workspace/git/operation",
        headers=headers,
        json={"root": "repo", "operation": "reset", "approval_id": approval_id},
    )
    assert executed.status_code == 200, executed.text
    assert executed.json()["executed"] is True
    assert (project / "app.py").read_text(encoding="utf-8") == "value = 1\n"

    reused = await client.post(
        "/v1/ops/workspace/git/operation",
        headers=headers,
        json={"root": "repo", "operation": "reset", "approval_id": approval_id},
    )
    assert reused.status_code == 409
    assert reused.json()["error"]["code"] == "approval_already_used"


async def test_git_clone_branch_selection_and_url_validation(
    client: AsyncClient, config: AppConfig
) -> None:
    if shutil.which("git") is None:
        pytest.skip("git is unavailable")
    csrf = await _csrf(client)
    headers = {"x-ops-csrf": csrf}
    source = Path(config.tasks.workspace_root) / "source"
    _init_repo(source, feature=True)
    url = source.resolve().as_uri()

    branches = await client.get("/v1/ops/workspace/git/branches", params={"url": url})
    assert branches.status_code == 200, branches.text
    assert {"main", "feature"} <= set(branches.json()["branches"])

    cloned = await client.post(
        "/v1/ops/workspace/git/clone",
        headers=headers,
        json={"url": url, "target": "imported", "branch": "feature"},
    )
    assert cloned.status_code == 200, cloned.text
    body = cloned.json()
    assert body["imported"] is True
    imported = Path(body["root"])
    assert (imported / "feature.txt").read_text(encoding="utf-8") == "feature branch\n"
    assert body["project"] is not None

    bad_scheme = await client.post(
        "/v1/ops/workspace/git/clone",
        headers=headers,
        json={"url": "http://example.com/repo.git", "target": "other"},
    )
    assert bad_scheme.status_code == 400
    credentials = await client.post(
        "/v1/ops/workspace/git/clone",
        headers=headers,
        json={"url": "https://user:pass@example.com/repo.git", "target": "other"},
    )
    assert credentials.status_code == 400
    escape = await client.post(
        "/v1/ops/workspace/git/clone",
        headers=headers,
        json={"url": url, "target": "../escape"},
    )
    assert escape.status_code == 400

    with pytest.raises(GitError):
        validate_clone_url("ssh://example.com/repo.git")
    git = GitWorkspace(imported)
    assert git.branch() == "feature"


async def test_workspace_conflict_upload_download_delete_and_metadata_protection(
    client: AsyncClient, config: AppConfig
) -> None:
    csrf = await _csrf(client)
    headers = {"x-ops-csrf": csrf}
    project = Path(config.tasks.workspace_root) / "demo"
    project.mkdir()
    target = project / "main.py"
    target.write_text("value = 1\n", encoding="utf-8")

    original = await client.get(
        "/v1/ops/workspace/file", params={"root": "demo", "path": "main.py"}
    )
    assert original.status_code == 200, original.text
    original_body = original.json()
    target.write_text("value = 2\n", encoding="utf-8")

    conflict = await client.put(
        "/v1/ops/workspace/file",
        headers=headers,
        json={
            "root": "demo",
            "path": "main.py",
            "content": "value = 3\n",
            "expected_sha256": original_body["sha256"],
        },
    )
    assert conflict.status_code == 409
    assert conflict.json()["error"]["code"] == "workspace_conflict"
    assert target.read_text(encoding="utf-8") == "value = 2\n"

    binary = project / "data.bin"
    binary.write_bytes(b"binary\x00data")
    downloaded = await client.get(
        "/v1/ops/workspace/file/download", params={"root": "demo", "path": "data.bin"}
    )
    assert downloaded.status_code == 200
    assert downloaded.content == b"binary\x00data"
    assert downloaded.headers["content-disposition"].startswith('attachment; filename="data.bin"')
    assert downloaded.headers["x-content-sha256"]

    protected = project / ".git"
    protected.mkdir()
    (protected / "config").write_text("[core]\n", encoding="utf-8")
    blocked_read = await client.get(
        "/v1/ops/workspace/file", params={"root": "demo", "path": ".git/config"}
    )
    assert blocked_read.status_code == 400
    blocked_download = await client.get(
        "/v1/ops/workspace/file/download", params={"root": "demo", "path": ".git/config"}
    )
    assert blocked_download.status_code == 400

    uploaded = await client.post(
        "/v1/ops/workspace/file/upload",
        headers=headers,
        json={
            "root": "demo",
            "path": "notes.txt",
            "content_base64": base64.b64encode(b"hello\n").decode(),
        },
    )
    assert uploaded.status_code == 200, uploaded.text
    assert (project / "notes.txt").read_text(encoding="utf-8") == "hello\n"

    duplicate = await client.post(
        "/v1/ops/workspace/file/upload",
        headers=headers,
        json={
            "root": "demo",
            "path": "notes.txt",
            "content_base64": base64.b64encode(b"other\n").decode(),
        },
    )
    assert duplicate.status_code == 409
    assert duplicate.json()["error"]["code"] == "workspace_conflict"

    deleted = await client.post(
        "/v1/ops/workspace/file/delete",
        headers=headers,
        json={
            "root": "demo",
            "path": "notes.txt",
            "expected_sha256": uploaded.json()["after_sha256"],
        },
    )
    assert deleted.status_code == 200, deleted.text
    assert not (project / "notes.txt").exists()

    changes = await client.get("/v1/ops/workspace/changes", params={"root": "demo"})
    assert changes.status_code == 200
    assert any(item["path"] == "notes.txt" for item in changes.json()["changes"])
    assert any(item["action"] == "delete" for item in changes.json()["changes"])
