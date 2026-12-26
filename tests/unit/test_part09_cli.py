from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
import yaml

from ops.cli.main import build_parser, main
from ops.gateway.state import studio_control_key


def test_help_lists_desktop_and_service_commands() -> None:
    help_text = build_parser().format_help()
    for command in ("start", "stop", "status", "logs", "doctor", "version", "update", "purge"):
        assert command in help_text


def test_version_json(capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OPS_BUILD_COMMIT", "abc123")
    monkeypatch.setenv("OPS_BUILD_DATE", "2026-01-01T00:00:00Z")
    main(["version", "--json"])
    payload = json.loads(capsys.readouterr().out)
    assert payload["version"]
    assert payload["commit"] == "abc123"
    assert payload["build_date"] == "2026-01-01T00:00:00Z"
    assert payload["python"]


@pytest.mark.parametrize("shell", ["bash", "zsh", "fish"])
def test_completion_scripts(shell: str, capsys: pytest.CaptureFixture[str]) -> None:
    main(["completion", shell])
    output = capsys.readouterr().out
    assert "ops" in output
    assert "start" in output


def test_purge_dry_run_lists_targets(
    config: Any, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = tmp_path / "ops.yaml"
    path.write_text(yaml.safe_dump(config.model_dump(mode="json")), encoding="utf-8")
    main(["purge", "--config", str(path), "--logs", "--dry-run"])
    payload = json.loads(capsys.readouterr().out)
    assert payload["dry_run"] is True
    assert any(item.endswith("gateway.log") for item in payload["targets"])
    assert payload["deleted"] == []


def test_purge_requires_a_target(
    config: Any, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = tmp_path / "ops.yaml"
    path.write_text(yaml.safe_dump(config.model_dump(mode="json")), encoding="utf-8")
    with pytest.raises(SystemExit, match="choose"):
        main(["purge", "--config", str(path), "--dry-run"])
    assert capsys.readouterr().out == ""


@pytest.mark.asyncio
async def test_status_exposes_mode_gate_and_session_controls(client: Any, state: Any) -> None:
    state.studio_controls[studio_control_key(None, "studio-live")] = {
        "paused": True,
        "pinned_model": "mock/strong",
    }
    response = await client.get("/v1/ops/status?session_id=studio-live")
    assert response.status_code == 200
    payload = response.json()
    assert payload["mode"] == "free_only"
    assert payload["gate"]["mode"] == "free_only"
    assert payload["paused"] is True
    assert payload["pinned_model"] == "mock/strong"
