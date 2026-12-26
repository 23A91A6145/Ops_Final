from __future__ import annotations

import os
import stat
import subprocess
import sys
from pathlib import Path

import pytest

from ops.agents.git_tools import GitWorkspace
from ops.config import VerifierConfig
from ops.verifier import runner as runner_mod
from ops.verifier.runner import Verifier
from ops.verifier.sandbox import ExecutionPolicy, is_bwrap_available


def test_verifier_defaults_require_sandbox_without_network() -> None:
    cfg = VerifierConfig()
    assert cfg.sandbox_required is True
    assert cfg.allow_network is False
    verifier = Verifier(cfg, logger=lambda event, **fields: None)
    policy = verifier.default_policy()
    assert policy.sandbox_required is True
    assert policy.network_access is False
    assert policy.workspace_access == "rw"


def test_verifier_fails_closed_when_sandbox_unavailable(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    marker = tmp_path / "should-not-exist.txt"
    script = tmp_path / "side_effect.py"
    script.write_text(
        f"from pathlib import Path; Path({str(marker)!r}).write_text('ran')\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(runner_mod, "is_bwrap_available", lambda: False)

    cfg = VerifierConfig(
        allowed_commands=[sys.executable],
        timeout_seconds=5.0,
        sandbox_required=True,
    )
    verifier = Verifier(cfg, logger=lambda event, **fields: None)
    result = verifier.run(tmp_path, [sys.executable, "side_effect.py"], check="test")

    assert result.passed is False
    assert result.unavailable is True
    assert result.sandbox_status == "unavailable"
    assert result.failure_reason is not None
    assert not marker.exists()


@pytest.mark.skipif(not is_bwrap_available(), reason="bubblewrap namespaces unavailable here")
def test_verifier_executes_inside_real_bwrap_sandbox(tmp_path: Path) -> None:
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    secret = tmp_path / "host-secret.txt"
    secret.write_text("TOP_SECRET", encoding="utf-8")

    (workspace / "check.py").write_text(
        "import os, socket\n"
        "from pathlib import Path\n"
        "Path('written.txt').write_text('ok', encoding='utf-8')\n"
        f"assert not Path({str(secret)!r}).exists(), 'host secret leaked'\n"
        "assert 'OPS_TEST_SECRET' not in os.environ, 'env secret leaked'\n"
        "try:\n"
        "    s = socket.socket(); s.settimeout(1); s.connect(('1.1.1.1', 53))\n"
        "    raise AssertionError('network should be blocked')\n"
        "except OSError:\n"
        "    pass\n"
        "print('1 passed in 0.01s')\n",
        encoding="utf-8",
    )
    os.environ["OPS_TEST_SECRET"] = "do-not-leak"
    try:
        cfg = VerifierConfig(
            allowed_commands=[sys.executable],
            timeout_seconds=10.0,
            sandbox_required=True,
            allow_network=False,
        )
        verifier = Verifier(cfg, logger=lambda event, **fields: None)
        result = verifier.run(workspace, [sys.executable, "check.py"], check="test")
        assert result.passed is True, result.raw_tail
        assert result.sandbox_status == "active"
        assert (workspace / "written.txt").read_text(encoding="utf-8") == "ok"

        # Verify read-only workspace policy blocks writes.
        ro_policy = ExecutionPolicy(
            sandbox_required=True,
            network_access=False,
            workspace_access="ro",
            timeout_seconds=10.0,
        )
        (workspace / "try_write.py").write_text(
            "from pathlib import Path; Path('ro_fail.txt').write_text('bad')\n",
            encoding="utf-8",
        )
        ro_result = verifier.run(
            workspace,
            [sys.executable, "try_write.py"],
            check="test",
            policy=ro_policy,
        )
        assert ro_result.passed is False
        assert ro_result.sandbox_status == "active"
        assert not (workspace / "ro_fail.txt").exists()
    finally:
        os.environ.pop("OPS_TEST_SECRET", None)


def test_git_workspace_blocks_untrusted_pre_commit_hook(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    env = {
        **os.environ,
        "GIT_AUTHOR_NAME": "Ops Test",
        "GIT_AUTHOR_EMAIL": "ops@example.test",
        "GIT_COMMITTER_NAME": "Ops Test",
        "GIT_COMMITTER_EMAIL": "ops@example.test",
    }
    subprocess.run(["git", "init"], cwd=repo, env=env, check=True, capture_output=True)
    hook_marker = tmp_path / "hook-ran.txt"
    hook = repo / ".git" / "hooks" / "pre-commit"
    hook.write_text(
        f"#!/bin/sh\necho pwned > {hook_marker}\nexit 1\n",
        encoding="utf-8",
    )
    os.chmod(hook, stat.S_IRWXU)

    (repo / "hello.py").write_text("print('hi')\n", encoding="utf-8")
    git = GitWorkspace(repo)
    git.stage(["hello.py"])
    committed = git.commit("safe commit without hooks")
    assert committed["committed"] is True
    assert not hook_marker.exists()


@pytest.mark.skipif(not is_bwrap_available(), reason="bubblewrap namespaces unavailable here")
def test_verifier_prepends_venv_bin_to_sandbox_path(tmp_path: Path) -> None:
    """Regression: python -m pytest must resolve the virtualenv inside bwrap."""
    (tmp_path / "test_sample.py").write_text("def test_ok(): assert True\n", encoding="utf-8")
    verifier = Verifier(
        VerifierConfig(timeout_seconds=15.0, sandbox_required=True, allow_network=False),
        logger=lambda event, **fields: None,
    )
    result = verifier.run(tmp_path, "python -m pytest -q", check="test")
    assert result.passed is True, result.raw_tail
    assert result.sandbox_status == "active"
