from __future__ import annotations

import importlib.util
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from ops.eval.suite import (
    BLUEPRINTS,
    compute_suite_hash,
    load_manifest,
    verify_suite,
    write_suite,
)


def test_suite_is_deterministic_and_frozen(tmp_path: Path) -> None:
    first = write_suite(tmp_path / "suite")
    manifest = load_manifest(first.parent)
    first_hash = manifest["suite_hash"]
    assert manifest["task_count"] == len(BLUEPRINTS) == 30
    assert manifest["frozen"] is True
    assert verify_suite(first.parent)["valid"] is True

    second = write_suite(tmp_path / "suite")
    assert load_manifest(second.parent)["suite_hash"] == first_hash
    assert compute_suite_hash(tmp_path / "suite") == first_hash


def test_suite_detects_tampering(tmp_path: Path) -> None:
    write_suite(tmp_path / "suite")
    target = tmp_path / "suite" / "bugfix" / "paginate" / "README.md"
    target.write_text("tampered", encoding="utf-8")
    result = verify_suite(tmp_path / "suite")
    assert result["valid"] is False
    assert result["actual"] != result["expected"]


def test_hidden_tests_pass_reference_and_fail_starter(tmp_path: Path) -> None:
    root = tmp_path / "suite"
    write_suite(root)
    task = root / "bugfix" / "paginate"
    reference = (task / "reference" / "solution.py").read_text(encoding="utf-8")
    hidden = task / "tests_hidden" / "test_solution.py"
    workspace = tmp_path / "workspace"
    (workspace / "starter").mkdir(parents=True)
    (workspace / "tests_hidden").mkdir(parents=True)
    shutil.copy2(hidden, workspace / "tests_hidden" / "test_solution.py")

    (workspace / "starter" / "solution.py").write_text(reference, encoding="utf-8")
    passed = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "tests_hidden/test_solution.py"],
        cwd=workspace,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert passed.returncode == 0, passed.stdout + passed.stderr

    (workspace / "starter" / "solution.py").write_text(
        "def paginate(items, page, size):\n    raise NotImplementedError\n", encoding="utf-8"
    )
    failed = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "tests_hidden/test_solution.py"],
        cwd=workspace,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert failed.returncode != 0


def test_reference_cases_match_blueprints(tmp_path: Path) -> None:
    root = tmp_path / "suite"
    write_suite(root)
    for blueprint in BLUEPRINTS:
        path = root / blueprint.category / blueprint.slug / "reference" / "solution.py"
        spec = importlib.util.spec_from_file_location(f"ref_{blueprint.category}", path)
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        function = getattr(module, blueprint.function)
        for args, expected in blueprint.cases:
            assert function(*args) == expected, blueprint.task_id


def test_unknown_task_is_rejected(tmp_path: Path) -> None:
    with pytest.raises(KeyError):
        from ops.eval.suite import blueprint_for

        blueprint_for("missing/task")
