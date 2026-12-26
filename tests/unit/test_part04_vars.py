from __future__ import annotations

import json
from pathlib import Path

import pytest

from ops.config import AppConfig
from ops.project.profile import ProjectVariableSpec, init_project
from ops.secrets.store import SecretStore
from ops.vars.manager import VariableManager, parse_env_file


def _profile_with_variables(project_root: Path) -> Path:
    profile = init_project(
        project_root,
        name="vars-demo",
        variables={
            "TEST_CMD": ProjectVariableSpec(kind="string", value="project pytest -q"),
            "API_TOKEN": ProjectVariableSpec(kind="secret", secret=True),
        },
        write=True,
    )
    assert profile.name == "vars-demo"
    return project_root / "ops.project.yaml"


def test_precedence_is_cli_env_project_then_global(
    config: AppConfig, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    project_root = tmp_path / "project"
    project_root.mkdir()
    _profile_with_variables(project_root)
    monkeypatch.setenv("TEST_CMD", "env pytest")
    Path(config.storage.variables).parent.mkdir(parents=True, exist_ok=True)
    Path(config.storage.variables).write_text("TEST_CMD: global pytest\n", encoding="utf-8")
    manager = VariableManager(config, project_root=project_root, cli={"TEST_CMD": "cli pytest"})
    result = manager.resolve("TEST_CMD")
    assert result.value == "cli pytest"
    assert result.source == "cli"
    manager_no_cli = VariableManager(config, project_root=project_root)
    assert manager_no_cli.resolve("TEST_CMD").source == "env"
    monkeypatch.delenv("TEST_CMD")
    assert manager_no_cli.resolve("TEST_CMD").value == "project pytest -q"


def test_secret_values_are_masked_everywhere(
    config: AppConfig, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("OPS_KEYSTORE_PASSWORD", "test-passphrase")
    project_root = tmp_path / "secure"
    project_root.mkdir()
    _profile_with_variables(project_root)
    secrets = SecretStore(config.storage.secret_store)
    manager = VariableManager(config, project_root=project_root, secrets=secrets)
    manager.set("API_TOKEN", "sk-visible-secret", secret=True)
    assert manager.resolve("API_TOKEN").value == "sk-visible-secret"
    listing = manager.list()
    rendered = json.dumps([item.as_dict() for item in listing])
    assert "sk-visible-secret" not in rendered
    assert all(item.masked for item in listing if item.secret)
    variables_file = Path(config.storage.variables)
    if variables_file.exists():
        assert "sk-visible-secret" not in variables_file.read_text(encoding="utf-8")


def test_env_import_dry_run_never_writes_values(config: AppConfig, tmp_path: Path) -> None:
    env_path = tmp_path / ".env"
    env_path.write_text(
        "export TEST_CMD='pytest -q'\nAPI_TOKEN=sk-imported-secret\n# comment\n",
        encoding="utf-8",
    )
    parsed = parse_env_file(env_path)
    assert parsed["TEST_CMD"] == "pytest -q"
    assert parsed["API_TOKEN"] == "sk-imported-secret"
    manager = VariableManager(config, project_root=tmp_path)
    report = manager.import_env(env_path, confirm=False)
    assert report.applied == 0
    assert "sk-imported-secret" not in json.dumps(report.as_dict())
    assert not Path(config.storage.variables).exists()


def test_invalid_variable_names_fail_with_actionable_errors(
    config: AppConfig, tmp_path: Path
) -> None:
    manager = VariableManager(config)
    with pytest.raises(ValueError, match="must match"):
        manager.set("BAD-NAME", "value")
    env_path = tmp_path / "bad.env"
    env_path.write_text("BAD-NAME=value\n", encoding="utf-8")
    with pytest.raises(ValueError, match="must match"):
        parse_env_file(env_path)
