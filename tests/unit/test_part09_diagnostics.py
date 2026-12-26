from __future__ import annotations

import json
import zipfile
from pathlib import Path

from ops.config import AppConfig
from ops.diagnostics import collect_files, preview, redact_text, write_bundle


def test_diagnostics_bundle_redacts_secrets(config: AppConfig, tmp_path: Path) -> None:
    secret = "sk-live-supersecretvalue123456"
    password = "correct-horse-battery-staple"
    config.server.password = password
    config.providers["mock"].api_key = secret
    Path(config.service.log_file).parent.mkdir(parents=True, exist_ok=True)
    Path(config.service.log_file).write_text(
        f"normal line\nAuthorization: Bearer {secret}\nkey={secret}\n", encoding="utf-8"
    )
    Path(config.storage.collector_log).parent.mkdir(parents=True, exist_ok=True)
    Path(config.storage.collector_log).write_text(f"collector {secret}\n", encoding="utf-8")
    Path(config.storage.explain_log).write_text(
        json.dumps(
            {
                "timestamp": "2026-01-01T00:00:00Z",
                "request_id": "req-1",
                "selected": {"model": "mock/weak"},
                "reason": f"used {secret}",
                "prompt": "must not be included",
            }
        )
        + "\n",
        encoding="utf-8",
    )
    doctor = {"version": "0.1.0", "keys": {"mock": True}, "token": secret}
    files = collect_files(
        config,
        doctor_report=doctor,
        service_status={"running": True, "pid": 123, "command": secret},
    )
    output = write_bundle(tmp_path / "diag.zip", files)
    assert output.exists()
    assert output.stat().st_mode & 0o777 == 0o600

    with zipfile.ZipFile(output) as archive:
        names = archive.namelist()
        payload = "\n".join(archive.read(name).decode("utf-8") for name in names)
    assert "normal line" in payload
    assert "mock/weak" in payload
    assert "[REDACTED]" in payload
    assert secret not in payload
    assert password not in payload
    assert "must not be included" not in payload
    assert "logs/gateway.log" in names
    assert "manifest.json" in names


def test_preview_and_redact_text() -> None:
    text = redact_text("token=abc123 sk-should-not-leak123456")
    assert "abc123" not in text
    assert "sk-should-not-leak123456" not in text
    previews = preview({"a.txt": "x" * 20, "b.txt": "short"}, chars=10)
    assert previews.as_dict()["files"][0]["preview"].endswith("...")
    assert previews.files["b.txt"] == "short"


def test_collect_files_skips_missing_logs(config: AppConfig) -> None:
    files = collect_files(config, doctor_report={}, service_status={})
    assert "README.txt" in files
    assert "config.redacted.json" in files
    assert "logs/gateway.log" not in files
