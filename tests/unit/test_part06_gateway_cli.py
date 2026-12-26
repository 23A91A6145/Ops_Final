from __future__ import annotations

import json
from pathlib import Path

import yaml
from httpx import AsyncClient

from ops.cli.main import main
from ops.config import AppConfig


def _project(root: Path) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    (root / "app.py").write_text("def retry():\n    return 1\n", encoding="utf-8")
    return root


async def test_agent_gateway_run_and_inspection_routes(
    client: AsyncClient, config: AppConfig, tmp_path: Path
) -> None:
    root = _project(tmp_path / "agent_project")
    response = await client.post(
        "/v1/ops/agents/run",
        json={"task": "Add retry tests", "project_root": str(root), "session_id": "http-session"},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["session_id"] == "http-session"
    assert body["state"] == "DONE"
    assert body["steps"]

    checkpoints = await client.get("/v1/ops/checkpoints/http-session")
    assert checkpoints.status_code == 200
    assert checkpoints.json()["checkpoints"]

    memory = await client.get("/v1/ops/memory/http-session")
    assert memory.status_code == 200
    assert "PLAN.md" in memory.json()["files"]

    events = await client.get("/v1/ops/agents/http-session/events")
    assert events.status_code == 200
    assert events.json()["events"]

    cancel = await client.post("/v1/ops/agents/http-session/cancel")
    assert cancel.status_code == 200
    assert cancel.json()["cancelled"] is True


async def test_agent_resume_route_uses_checkpoint(client: AsyncClient, tmp_path: Path) -> None:
    root = _project(tmp_path / "resume_project")
    body = {"task": "Add retry tests", "project_root": str(root), "session_id": "http-resume"}
    first = await client.post("/v1/ops/agents/run", json=body)
    assert first.status_code == 200
    resume = await client.post("/v1/ops/agents/http-resume/resume")
    assert resume.status_code == 200
    assert resume.json()["resumed"] is True


def test_agent_and_memory_cli_with_config(
    config: AppConfig, tmp_path: Path, capsys: object
) -> None:
    root = _project(tmp_path / "cli_project")
    config_path = tmp_path / "ops.yaml"
    config_path.write_text(yaml.safe_dump(config.model_dump(), sort_keys=True), encoding="utf-8")
    main(
        [
            "agent",
            "run",
            "Add retry tests",
            "--config",
            str(config_path),
            "--root",
            str(root),
            "--session",
            "cli-session",
        ]
    )
    output = capsys.readouterr().out  # type: ignore[attr-defined]
    payload = json.loads(output)
    assert payload["state"] == "DONE"
    assert payload["session_id"] == "cli-session"

    main(["memory", "show", "cli-session", "--config", str(config_path)])
    memory = json.loads(capsys.readouterr().out)  # type: ignore[attr-defined]
    assert "PLAN.md" in memory["files"]

    main(["checkpoint", "list", "--session", "cli-session", "--config", str(config_path)])
    checkpoints = json.loads(capsys.readouterr().out)  # type: ignore[attr-defined]
    assert checkpoints["checkpoints"]

    main(["agent", "demo", "--config", str(config_path), "--mock"])
    demo = json.loads(capsys.readouterr().out)  # type: ignore[attr-defined]
    assert demo["state"] == "DONE"
    assert demo["demo"]["provider_b_calls"] >= 1
