from __future__ import annotations

import base64
from pathlib import Path

import pytest
from httpx import AsyncClient

from ops.config import AppConfig
from ops.tasks.api import TaskCreate, TaskService, UploadPayload


def _fixture_project(root: Path) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    app = root / "app.py"
    app.write_text("def retry():\n    return 1\n", encoding="utf-8")
    (root / "README.md").write_text("# Demo\n\nRetry notes.\n", encoding="utf-8")
    return root


def test_task_service_persists_task_and_artifacts(config: AppConfig, tmp_path: Path) -> None:
    root = _fixture_project(tmp_path / "project")
    root.mkdir(exist_ok=True)
    service = TaskService(config)
    task = service.submit(
        TaskCreate(
            text="Fix retry",
            project_root=str(root),
            files=[
                UploadPayload(
                    name="notes.md",
                    content_base64=base64.b64encode(b"# Notes\nretry").decode(),
                )
            ],
        )
    )
    assert task.status in {"ready", "indexed", "created"}
    loaded = service.get(task.task_id)
    assert loaded.text == "Fix retry"
    assert loaded.artifacts
    assert Path(loaded.artifacts["context"]).exists()


@pytest.mark.asyncio
async def test_task_routes_create_and_read(client: AsyncClient, tmp_path: Path) -> None:
    root = _fixture_project(tmp_path / "http_project")
    root.mkdir(exist_ok=True)
    response = await client.post(
        "/v1/ops/tasks",
        json={"text": "Inspect retry", "project_root": str(root)},
    )
    assert response.status_code == 200
    task_id = response.json()["task_id"]
    status = await client.get(f"/v1/ops/tasks/{task_id}")
    assert status.status_code == 200
    assert status.json()["text"] == "Inspect retry"


def test_task_rejects_project_outside_workspace(config: AppConfig) -> None:
    service = TaskService(config)
    with pytest.raises(ValueError, match="outside workspace"):
        service.submit(TaskCreate(text="bad", project_root="/etc"))
