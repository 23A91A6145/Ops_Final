"""Tests for the stdlib environment preflight (PART_12)."""

from __future__ import annotations

import importlib.util
import json
import socket
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _load_preflight():
    spec = importlib.util.spec_from_file_location("preflight", ROOT / "scripts" / "preflight.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def test_python_version_bounds() -> None:
    preflight = _load_preflight()
    assert preflight.check_python((3, 11, 9)).status == "FAIL"
    assert preflight.check_python((3, 12, 0)).status == "PASS"
    assert preflight.check_python((3, 14, 4)).status == "PASS"
    assert preflight.check_python((3, 15, 0)).status == "FAIL"


def test_env_keys_never_leak_values() -> None:
    preflight = _load_preflight()
    secret = "super-secret-value"
    checks = preflight.check_env_keys({"GROQ_API_KEY": secret})
    rendered = " ".join(f"{c.name} {c.detail} {c.next_step}" for c in checks)
    assert secret not in rendered
    groq = next(c for c in checks if c.name == "key:groq")
    assert groq.status == "PASS"
    missing = next(c for c in checks if c.name == "key:gemini")
    assert missing.status == "WARN"


def test_config_checks_follow_files(tmp_path: Path) -> None:
    preflight = _load_preflight()
    missing = preflight.check_configs(tmp_path)
    assert all(c.status == "WARN" for c in missing)
    for name in preflight.CONFIG_FILES:
        (tmp_path / name).write_text("", encoding="utf-8")
    present = preflight.check_configs(tmp_path)
    assert all(c.status == "PASS" for c in present)


def test_disk_and_venv_checks(tmp_path: Path) -> None:
    preflight = _load_preflight()
    assert preflight.check_disk(tmp_path).status in {"PASS", "WARN"}
    assert preflight.check_venv(tmp_path).status == "WARN"
    (tmp_path / ".venv").mkdir()
    assert preflight.check_venv(tmp_path).status == "PASS"


def test_port_in_use_is_warned() -> None:
    preflight = _load_preflight()
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        sock.listen(1)
        port = sock.getsockname()[1]
        assert preflight.check_port("127.0.0.1", port).status == "WARN"


def test_main_json_is_valid(tmp_path: Path, capsys) -> None:
    preflight = _load_preflight()
    for name in preflight.CONFIG_FILES:
        (tmp_path / name).write_text("", encoding="utf-8")
    code = preflight.main(["--json", "--root", str(tmp_path)])
    assert code in {0, 1}
    checks = json.loads(capsys.readouterr().out)
    assert isinstance(checks, list) and checks
    assert all({"name", "status", "detail"} <= set(check) for check in checks)
