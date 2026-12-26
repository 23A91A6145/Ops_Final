from __future__ import annotations

import base64
import json
import os
import sys
from pathlib import Path
from typing import Any

import pytest
import yaml
from httpx import ASGITransport, AsyncClient

from ops.cli.main import main
from ops.disk import audit, rotate_if_needed
from ops.gateway.app import create_app
from ops.gateway.security import binding_error, is_loopback, parse_basic_password
from ops.paths import is_frozen, project_root, resource_path
from ops.service import GatewayService

ROOT = Path(__file__).resolve().parents[2]


def test_resource_path_honours_pyinstaller(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(sys, "_MEIPASS", str(tmp_path), raising=False)
    assert is_frozen() is True
    assert project_root() == tmp_path
    assert resource_path("web", "studio") == tmp_path / "web" / "studio"


def test_project_root_falls_back_to_repo(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delattr(sys, "_MEIPASS", raising=False)
    assert is_frozen() is False
    assert (project_root() / "pyproject.toml").exists()


def test_resource_root_override(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.delattr(sys, "_MEIPASS", raising=False)
    monkeypatch.setenv("OPS_RESOURCE_ROOT", str(tmp_path))
    assert project_root() == tmp_path
    assert resource_path("data_hub", "schema.sql") == tmp_path / "data_hub" / "schema.sql"


def test_disk_audit_reports_components(config: Any, tmp_path: Path) -> None:
    explain = tmp_path / "explain.jsonl"
    explain.write_text("x" * 500, encoding="utf-8")
    config.storage.explain_log = str(explain)
    report = audit(config)
    components = report["components"]
    assert components["traces"]["bytes"] >= 500
    assert report["app_bytes"] > 0
    assert report["app_target_bytes"] == 200 * 1024 * 1024
    assert isinstance(report["app_within_target"], bool)


def test_rotate_if_needed(tmp_path: Path) -> None:
    path = tmp_path / "explain.jsonl"
    path.write_text("a" * 50, encoding="utf-8")
    rotated = rotate_if_needed(path, max_bytes=10, backups=2)
    assert rotated == tmp_path / "explain.jsonl.1"
    assert not path.exists()
    path.write_text("b" * 50, encoding="utf-8")
    rotate_if_needed(path, max_bytes=10, backups=2)
    assert (tmp_path / "explain.jsonl.1").read_text(encoding="utf-8").startswith("b")
    assert (tmp_path / "explain.jsonl.2").read_text(encoding="utf-8").startswith("a")


def test_rotate_zero_backups_deletes(tmp_path: Path) -> None:
    path = tmp_path / "traces.jsonl"
    path.write_text("a" * 50, encoding="utf-8")
    assert rotate_if_needed(path, max_bytes=10, backups=0) is None
    assert not path.exists()


def test_purge_traces_older_than_filters_by_age(
    config: Any, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    explain = tmp_path / "explain.jsonl"
    rotated = tmp_path / "explain.jsonl.1"
    explain.write_text("new\n", encoding="utf-8")
    rotated.write_text("old\n", encoding="utf-8")
    stale = 1.0
    os.utime(rotated, (stale, stale))
    config.storage.explain_log = str(explain)
    config.service.log_file = str(tmp_path / "logs" / "gateway.log")
    config_path = tmp_path / "ops.yaml"
    config_path.write_text(yaml.safe_dump(config.model_dump(mode="json")), encoding="utf-8")

    main(["purge", "--config", str(config_path), "--traces", "--older-than", "7", "--dry-run"])
    payload = json.loads(capsys.readouterr().out)
    assert payload["older_than_days"] == 7.0
    assert str(rotated) in payload["targets"]
    assert str(explain) not in payload["targets"]


def test_purge_older_than_requires_traces(config: Any, tmp_path: Path) -> None:
    config_path = tmp_path / "ops.yaml"
    config_path.write_text(yaml.safe_dump(config.model_dump(mode="json")), encoding="utf-8")
    with pytest.raises(SystemExit, match="--traces"):
        main(["purge", "--config", str(config_path), "--logs", "--older-than", "1", "--dry-run"])


def test_basic_auth_parsing() -> None:
    encoded = base64.b64encode(b":s3cret").decode()
    assert parse_basic_password(f"Basic {encoded}") == "s3cret"
    assert parse_basic_password("Bearer token") is None
    assert parse_basic_password("Basic !!!") is None


def test_binding_error_and_loopback() -> None:
    assert is_loopback("127.0.0.1")
    assert is_loopback("localhost")
    assert not is_loopback("0.0.0.0")
    assert binding_error("127.0.0.1", None) is None
    assert binding_error("0.0.0.0", "pw") is None
    assert "password" in (binding_error("0.0.0.0", None) or "")


def test_service_refuses_remote_bind_without_password(config: Any, tmp_path: Path) -> None:
    from ops.service import ServiceError

    config.server.password = None
    with pytest.raises(ServiceError, match="password"):
        GatewayService(config, host="0.0.0.0", cwd=tmp_path)


def test_frozen_service_command(
    monkeypatch: pytest.MonkeyPatch, config: Any, tmp_path: Path
) -> None:
    monkeypatch.setattr(sys, "_MEIPASS", str(tmp_path), raising=False)
    service = GatewayService(config, cwd=tmp_path)
    command = service._command()
    assert command[1:] == ["serve"]


@pytest.mark.asyncio
async def test_remote_gate_requires_basic_auth(state: Any) -> None:
    state.config.server.host = "0.0.0.0"
    state.config.server.password = "s3cret"
    app = create_app(state=state)
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        health = await client.get("/healthz")
        assert health.status_code == 200
        denied = await client.get("/v1/models")
        assert denied.status_code == 401
        assert denied.headers.get("www-authenticate")
        encoded = base64.b64encode(b":s3cret").decode()
        allowed = await client.get("/v1/models", headers={"Authorization": f"Basic {encoded}"})
        assert allowed.status_code == 200


def test_pwa_assets_and_manifest() -> None:
    studio = ROOT / "web" / "studio"
    manifest = json.loads((studio / "manifest.webmanifest").read_text(encoding="utf-8"))
    assert manifest["id"] == "/app/"
    assert manifest["start_url"] == "/app/"
    assert "standalone" in manifest["display_override"]
    assert {icon["sizes"] for icon in manifest["icons"]} >= {"192x192", "512x512"}
    assert (studio / "service-worker.js").exists()
    worker = (studio / "service-worker.js").read_text(encoding="utf-8")
    assert "isPrivatePath" in worker
    assert (studio / "icon-192.png").exists()
    assert (studio / "icon-512.png").exists()
    index = (studio / "index.html").read_text(encoding="utf-8")
    assert "manifest.webmanifest" in index


def test_downloads_manifest_is_valid() -> None:
    payload = json.loads((ROOT / "web" / "site" / "downloads.json").read_text(encoding="utf-8"))
    assert payload["version"]
    assert isinstance(payload["files"], list)
    assert "requirements" in payload


def test_packaging_scripts_exist() -> None:
    for name in (
        "package_linux.sh",
        "install.sh",
        "uninstall.sh",
        "package_macos.sh",
        "package_windows.ps1",
        "install.ps1",
        "uninstall.ps1",
    ):
        assert (ROOT / "scripts" / name).exists()
