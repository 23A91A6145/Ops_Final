from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_python_module_cli_entrypoint() -> None:
    result = subprocess.run(
        [sys.executable, "-m", "ops.cli", "--help"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert result.returncode == 0, result.stderr
    assert "usage: ops" in result.stdout
    assert "serve" in result.stdout


def test_python_module_package_entrypoint() -> None:
    result = subprocess.run(
        [sys.executable, "-m", "ops", "--version"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert result.returncode == 0, result.stderr
    assert "0.1.0.dev1" in result.stdout
