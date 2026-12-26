from __future__ import annotations

import sys
from pathlib import Path

import yaml

from ops.cli.main import main
from ops.project.profile import detect_project, save_profile
from ops.providers.base import ChatMessage, ChatRequest
from ops.router.classifier import classify_task
from ops.router.explain import DecisionLog
from ops.router.policy import Candidate


def _config_file(config: object, path: Path) -> Path:
    target = path / "ops.yaml"
    target.write_text(
        yaml.safe_dump(config.model_dump(mode="json"), sort_keys=True), encoding="utf-8"
    )
    return target


def test_explain_cli_shows_last_decision(config: object, tmp_path: Path, capsys: object) -> None:
    path = _config_file(config, tmp_path)
    request = ChatRequest(
        model="auto",
        messages=[ChatMessage(role="user", content="Fix the failing pytest test")],
    )
    candidate = Candidate("mock", "mock/strong", "free", 2.1)
    DecisionLog(config.storage.explain_log).record(
        request_id="req-cli",
        requested_model="auto",
        classification=classify_task(request),
        candidates=[candidate],
        selected=candidate,
        reason="selected by score",
    )
    main(["explain", "--last", "--config", str(path)])
    output = capsys.readouterr().out
    assert "req-cli" in output
    assert "mock/strong" in output


def test_verify_cli_runs_project_commands(config: object, tmp_path: Path, capsys: object) -> None:
    root = tmp_path / "project"
    root.mkdir(parents=True)
    (root / "ok.py").write_text("print('4 passed in 0.01s')\n", encoding="utf-8")
    profile = detect_project(root)
    profile.commands["test"] = f"{sys.executable} ok.py"
    save_profile(root, profile)
    config.verifier.allowed_commands = [sys.executable, "python", "pytest", "ruff"]
    path = _config_file(config, tmp_path)
    main(["verify", "--root", str(root), "--check", "test", "--config", str(path)])
    output = capsys.readouterr().out
    assert '"passed": true' in output.lower()
    assert "test" in output
