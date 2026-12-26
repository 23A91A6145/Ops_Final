from __future__ import annotations

import json
from pathlib import Path

import pytest

from ops.cli.main import main


def _project(root: Path) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    (root / "pyproject.toml").write_text(
        '[project]\nname = "cli-demo"\n\n[tool.pytest.ini_options]\naddopts = "-q"\n',
        encoding="utf-8",
    )
    (root / "app.py").write_text("def retry():\n    return 1\n", encoding="utf-8")
    return root


def test_cli_init_and_vars_list_masks_secrets(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("OPS_KEYSTORE_PASSWORD", "cli-passphrase")
    project = _project(tmp_path / "project")
    main(["init", "--root", str(project), "--name", "cli-demo"])
    init_output = json.loads(capsys.readouterr().out)
    assert init_output["name"] == "cli-demo"
    assert (project / "ops.project.yaml").exists()
    main(["vars", "set", "API_TOKEN", "sk-cli-secret", "--secret", "--root", str(project)])
    capsys.readouterr()
    main(["vars", "list", "--root", str(project)])
    listed = capsys.readouterr().out
    assert "sk-cli-secret" not in listed
    assert "API_TOKEN" in listed


def test_cli_task_submit_returns_task_id(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(tmp_path)
    project = _project(tmp_path / "task_project")
    main(["task", "submit", "Fix retry", "--root", str(project)])
    created = json.loads(capsys.readouterr().out)
    task_id = created["task_id"]
    assert task_id.startswith("task-")
    assert created["status"] == "ready"
    main(["task", "status", task_id])
    status = json.loads(capsys.readouterr().out)
    assert status["text"] == "Fix retry"
