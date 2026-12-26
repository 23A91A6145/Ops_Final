from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

import pytest

from ops.eval.matrix import (
    build_schedule,
    extract_code,
    load_tasks,
    read_records,
    run_matrix,
)
from ops.eval.suite import write_suite


def test_schedule_respects_hourly_quota(tmp_path: Path) -> None:
    write_suite(tmp_path / "suite")
    tasks = load_tasks(tmp_path / "suite")
    schedule = build_schedule(tasks, ["a", "b"], repetitions=2, requests_per_hour=7)
    counts = Counter(run.scheduled_hour for run in schedule)
    assert len(schedule) == 30 * 2 * 2
    assert max(counts.values()) <= 7


def test_mock_matrix_is_resumable(tmp_path: Path) -> None:
    write_suite(tmp_path / "suite")
    output = tmp_path / "matrix.jsonl"
    first = run_matrix(
        tmp_path / "suite",
        output,
        models=["mock/weak", "mock/strong"],
        repetitions=1,
        requests_per_hour=10,
    )
    assert first["written"] == 60
    records = read_records(output)
    assert len(records) == 60
    assert all(record.is_synthetic for record in records)
    assert all(record.mode == "mock" for record in records)
    assert {record.model for record in records} == {"mock/weak", "mock/strong"}

    second = run_matrix(
        tmp_path / "suite",
        output,
        models=["mock/weak", "mock/strong"],
        repetitions=1,
        requests_per_hour=10,
    )
    assert second["written"] == 0
    assert second["skipped"] == 60
    assert len(read_records(output)) == 60


def test_mock_matrix_changes_with_seed(tmp_path: Path) -> None:
    write_suite(tmp_path / "suite")
    first = tmp_path / "first.jsonl"
    second = tmp_path / "second.jsonl"
    run_matrix(tmp_path / "suite", first, models=["mock/mid"], seed=1)
    run_matrix(tmp_path / "suite", second, models=["mock/mid"], seed=2)
    first_rows = [row.as_dict() for row in read_records(first)]
    second_rows = [row.as_dict() for row in read_records(second)]
    assert first_rows != second_rows


def test_matrix_rejects_tampered_suite(tmp_path: Path) -> None:
    write_suite(tmp_path / "suite")
    manifest = tmp_path / "suite" / "manifest.json"
    payload = json.loads(manifest.read_text(encoding="utf-8"))
    payload["suite_hash"] = "0" * 64
    manifest.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(ValueError, match="suite hash mismatch"):
        load_tasks(tmp_path / "suite")


def test_extract_code_uses_fenced_block() -> None:
    text = "Here is the fix.\n```python\ndef f():\n    return 1\n```\nThanks"
    assert extract_code(text) == "def f():\n    return 1\n"
    assert extract_code("plain") == "plain\n"
