from __future__ import annotations

import os
import sys
from pathlib import Path

from ops.config import VerifierConfig
from ops.verifier.parsers import parse_output
from ops.verifier.runner import Verifier


def _verifier(tmp_path: Path, **overrides: object) -> Verifier:
    values: dict[str, object] = {
        "allowed_commands": [
            sys.executable,
            "python",
            "pytest",
            "ruff",
            "npm",
            "node",
            "go",
            "cargo",
        ],
        "timeout_seconds": 2.0,
        "max_output_chars": 2000,
    }
    values.update(overrides)
    config = VerifierConfig.model_validate(values)
    return Verifier(config, logger=lambda event, **fields: None)


def test_verifier_runs_passing_and_failing_commands(tmp_path: Path) -> None:
    (tmp_path / "pass_case.py").write_text("print('1 passed in 0.01s')\n", encoding="utf-8")
    (tmp_path / "fail_case.py").write_text(
        "print('2 failed, 8 passed')\nraise SystemExit(1)\n", encoding="utf-8"
    )
    verifier = _verifier(tmp_path)
    passed = verifier.run(tmp_path, f"{sys.executable} pass_case.py", check="test")
    failed = verifier.run(tmp_path, f"{sys.executable} fail_case.py", check="test")
    assert passed.passed is True
    assert failed.passed is False
    assert failed.failed >= 2


def test_verifier_rejects_shell_and_path_traversal(tmp_path: Path) -> None:
    verifier = _verifier(tmp_path)
    shell = verifier.run(tmp_path, f"{sys.executable} -c 'print(1)' && echo pwned", check="test")
    escape = verifier.run(tmp_path, f"{sys.executable} ../outside.py", check="test")
    assert shell.unavailable is True
    assert escape.unavailable is True
    assert any("shell" in item for item in shell.errors)
    assert any("traversal" in item for item in escape.errors)


def test_verifier_handles_timeout_missing_tool_and_output_cap(tmp_path: Path) -> None:
    (tmp_path / "slow.py").write_text("import time\ntime.sleep(2)\n", encoding="utf-8")
    (tmp_path / "loud.py").write_text("print('x' * 10000)\n", encoding="utf-8")
    timeout_verifier = _verifier(tmp_path, timeout_seconds=0.1)
    capped_verifier = _verifier(tmp_path, max_output_chars=120)
    timeout = timeout_verifier.run(tmp_path, f"{sys.executable} slow.py", check="test")
    missing = timeout_verifier.run(tmp_path, "definitely_not_a_tool --version", check="lint")
    loud = capped_verifier.run(tmp_path, f"{sys.executable} loud.py", check="build")
    assert timeout.timed_out is True
    assert missing.unavailable is True
    assert len(loud.raw_tail) <= 120


def test_verifier_env_prepends_active_python_bin() -> None:
    env = Verifier._env()
    assert env["PATH"].split(os.pathsep)[0] == str(Path(sys.executable).parent)


def test_verifier_runs_project_commands_and_reports_summary(tmp_path: Path) -> None:
    (tmp_path / "ok.py").write_text("print('3 passed')\n", encoding="utf-8")
    report = _verifier(tmp_path).verify_all(
        tmp_path,
        {"test": f"{sys.executable} ok.py", "lint": f"{sys.executable} ok.py"},
        checks=["test", "lint"],
    )
    assert report.passed is True
    assert report.failed == 0
    assert report.summary
    assert len(report.results) == 2


def test_pytest_parser_accepts_quiet_success_without_count() -> None:
    result = parse_output(
        "test",
        "warnings summary\n.                                                              [100%]\n",
        0,
    )
    assert result.passed is True
    assert result.failed == 0
    assert "0 passed" not in result.summary


def test_parsers_cover_pytest_jest_ruff_eslint_and_tsc() -> None:
    pytest_result = parse_output("test", "4 failed, 16 passed in 1.2s", 1)
    jest_result = parse_output("test", "Tests: 2 failed, 9 total", 1)
    ruff_result = parse_output("lint", "Found 3 errors.", 1)
    eslint_result = parse_output("lint", "5 problems (2 errors, 3 warnings)", 1)
    tsc_result = parse_output("build", "error TS2345: bad argument", 2)
    assert pytest_result.failed == 4
    assert jest_result.failed == 2
    assert ruff_result.failed == 3
    assert eslint_result.failed == 2
    assert tsc_result.failed == 1
    assert all(
        not item.passed
        for item in (pytest_result, jest_result, ruff_result, eslint_result, tsc_result)
    )


def test_verifier_without_configured_commands_is_skipped_not_failed(tmp_path: Path) -> None:
    report = _verifier(tmp_path).verify_all(tmp_path, {}, checks=["test"])
    assert report.skipped is True
    assert report.passed is False
    assert report.failed == 0
    assert report.as_dict()["skipped"] is True
    assert report.results[0].unavailable is True
    assert report.results[0].command == ()
