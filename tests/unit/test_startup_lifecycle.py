from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from ops.cli.main import _command_restart, build_parser
from ops.config import load_config

ROOT = Path(__file__).resolve().parents[2]


def test_root_package_has_integrated_dev_script() -> None:
    payload = json.loads((ROOT / "package.json").read_text(encoding="utf-8"))
    scripts = payload["scripts"]
    assert scripts["dev"] == "bash scripts/dev.sh"
    assert scripts["dev:web"] == "bash scripts/dev-web.sh"
    assert scripts["open"] == "bash scripts/open.sh"
    assert scripts["health"] == "bash scripts/health.sh"
    for name in ("dev.sh", "dev-web.sh", "open.sh", "health.sh", "ensure-local-config.sh"):
        assert (ROOT / "scripts" / name).is_file()


def test_ops_yaml_example_loads() -> None:
    config = load_config(ROOT / "ops.yaml.example")
    assert "ollama" in config.providers
    assert config.server.host == "127.0.0.1"


def test_help_and_completion_include_restart() -> None:
    assert "restart" in build_parser().format_help()
    from ops.cli.completion import COMMANDS

    assert COMMANDS["restart"] == ["--config", "--mock", "--host", "--port", "--force", "--help"]


def test_restart_command_preserves_recorded_target(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[dict[str, Any]] = []

    def fake_service(
        args: Any,
        *,
        mock: bool | None = None,
        host: str | None = None,
        port: int | None = None,
    ) -> Any:
        calls.append({"mock": mock, "host": host, "port": port})
        if len(calls) == 1:
            return SimpleNamespace(
                status=lambda: SimpleNamespace(host="127.0.0.1", port=9123),
                recorded_mock=lambda: True,
            )
        return SimpleNamespace(
            restart=lambda force=False: SimpleNamespace(
                as_dict=lambda: {"running": True, "force": force, "pid": 42}
            )
        )

    monkeypatch.setattr("ops.cli.main._service", fake_service)
    args = build_parser().parse_args(["restart"])
    _command_restart(args)
    assert calls == [
        {"mock": None, "host": None, "port": None},
        {"mock": True, "host": "127.0.0.1", "port": 9123},
    ]
    payload = json.loads(capsys.readouterr().out)
    assert payload == {"force": False, "pid": 42, "running": True}


def test_cli_missing_config_exits_without_traceback(tmp_path: Path) -> None:
    env = os.environ.copy()
    env.pop("PYTHONPATH", None)
    completed = subprocess.run(
        [sys.executable, "-m", "ops.cli.main", "serve", "--config", "ops.yaml"],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert completed.returncode != 0
    assert "config file not found: ops.yaml" in completed.stderr
    assert "repository root" in completed.stderr
    assert "Traceback" not in completed.stderr


def test_ensure_local_config_copies_examples_without_overwriting(tmp_path: Path) -> None:
    scripts = tmp_path / "scripts"
    scripts.mkdir()
    (scripts / "ensure-local-config.sh").write_text(
        (ROOT / "scripts" / "ensure-local-config.sh").read_text(encoding="utf-8"),
        encoding="utf-8",
    )
    (tmp_path / "ops.yaml.example").write_text(
        "version: 1\nserver:\n  port: 8787\n", encoding="utf-8"
    )
    (tmp_path / "limits.yaml.example").write_text("version: 1\nlimits: []\n", encoding="utf-8")
    (tmp_path / "provider_training.yaml.example").write_text("version: 1\n", encoding="utf-8")
    (tmp_path / "limits.yaml").write_text("custom: true\n", encoding="utf-8")

    first = subprocess.run(
        ["bash", str(scripts / "ensure-local-config.sh")],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert first.returncode == 0, first.stderr
    assert "created ops.yaml from ops.yaml.example" in first.stdout
    assert "created provider_training.yaml from provider_training.yaml.example" in first.stdout
    assert "created limits.yaml" not in first.stdout
    assert (tmp_path / "ops.yaml").read_text(encoding="utf-8").startswith("version: 1")
    assert (tmp_path / "limits.yaml").read_text(encoding="utf-8") == "custom: true\n"
    assert (tmp_path / "provider_training.yaml").read_text(encoding="utf-8") == "version: 1\n"

    second = subprocess.run(
        ["bash", str(scripts / "ensure-local-config.sh")],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert second.returncode == 0, second.stderr
    assert second.stdout == ""


def test_dev_web_warns_clearly_when_gateway_unreachable(tmp_path: Path) -> None:
    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    fake_curl = fake_bin / "curl"
    fake_curl.write_text("#!/usr/bin/env bash\nexit 22\n", encoding="utf-8")
    fake_curl.chmod(0o755)
    fake_npm = fake_bin / "npm"
    fake_npm.write_text(
        '#!/usr/bin/env bash\necho "npm $*"\necho "target=$OPS_GATEWAY_URL"\n',
        encoding="utf-8",
    )
    fake_npm.chmod(0o755)
    env = os.environ.copy()
    env["PATH"] = f"{fake_bin}:/usr/bin:/bin"
    env["OPS_GATEWAY_URL"] = "http://127.0.0.1:9999"
    completed = subprocess.run(
        ["bash", str(ROOT / "scripts" / "dev-web.sh")],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert completed.returncode == 0, completed.stderr
    assert "gateway is not reachable at http://127.0.0.1:9999" in completed.stderr
    assert "npm run dev -w @ops/web" in completed.stdout
    assert "target=http://127.0.0.1:9999" in completed.stdout
