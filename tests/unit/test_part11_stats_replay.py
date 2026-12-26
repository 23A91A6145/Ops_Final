from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

from ops.eval.matrix import MatrixRecord, read_records, run_matrix
from ops.eval.replay import run_replay, save_replay, summarize_pairs
from ops.eval.report import build_report
from ops.eval.stats import (
    bca_ci,
    holm,
    mcnemar,
    paired_binary,
    wilcoxon,
    write_csv,
    write_markdown,
    write_svg_bar_chart,
)
from ops.eval.suite import write_suite


def _record(task: str, model: str, passed: bool, trial: int = 1) -> MatrixRecord:
    return MatrixRecord(
        suite_hash="abc",
        task_id=task,
        model=model,
        trial=trial,
        passed=passed,
        tokens=100,
        latency_ms=10.0,
        cost_usd=0.001,
        error=None,
        status="passed" if passed else "failed",
        scheduled_hour=0,
        scheduled_at=datetime(2026, 12, 2, tzinfo=UTC).isoformat(),
        is_synthetic=True,
        mode="mock",
    )


def test_mcnemar_exact_and_midp() -> None:
    baseline = [True] * 10 + [False] * 2
    treatment = [False] * 10 + [True] * 2
    exact = mcnemar(baseline, treatment)
    assert exact["treatment_only"] == 2.0
    assert exact["baseline_only"] == 10.0
    assert exact["p_value"] < 0.05
    assert exact["method"] == 0.0

    baseline = [True] * 15 + [False] * 15
    treatment = [False] * 15 + [True] * 15
    mid = mcnemar(baseline, treatment)
    assert mid["discordant"] == 30.0
    assert mid["method"] == 1.0
    assert mid["p_value"] <= 1.0


def test_wilcoxon_bca_holm_and_paired_binary() -> None:
    result = wilcoxon([1, 2, 3, 4, 5])
    assert result["n"] == 5.0
    assert result["effect_size"] == 1.0
    assert 0.0 <= result["p_value"] <= 1.0

    low, high = bca_ci([1, 2, 3, 4, 5], resamples=500, seed=1)
    assert low <= 3.0 <= high
    assert holm([0.01, 0.04, 0.03]) == [0.03, 0.06, 0.06]

    paired = paired_binary([True, True, False, False], [True, False, True, False], resamples=500)
    assert paired.n == 4
    assert paired.method == "exact McNemar"
    assert paired.ci_low <= paired.risk_difference <= paired.ci_high


def test_table_and_figure_writers(tmp_path: Path) -> None:
    rows = [{"policy": "ops", "rate": 0.5}]
    assert write_csv(tmp_path / "out.csv", rows).read_text(encoding="utf-8").startswith("policy")
    assert "ops" in write_markdown(tmp_path / "out.md", rows, "Caption").read_text(encoding="utf-8")
    svg = write_svg_bar_chart(
        tmp_path / "out.svg", title="Title", labels=["a"], values=[1.0], caption="n=1"
    )
    assert svg.read_text(encoding="utf-8").startswith("<svg")


def test_replay_is_deterministic_and_quota_aware() -> None:
    records = [
        _record("t1", "weak", False),
        _record("t1", "strong", True),
        _record("t2", "weak", True),
        _record("t2", "strong", True),
        _record("t3", "weak", False),
        _record("t3", "strong", False),
        _record("t4", "weak", True),
        _record("t4", "strong", True),
    ]
    first = run_replay(records, budgets=(2, 4), deadline_hours=24.0, seed=7)
    second = run_replay(records, budgets=(2, 4), deadline_hours=24.0, seed=7)
    assert first == second
    assert len(first["summaries"]) == 22
    assert all(0.0 <= row["completion_rate"] <= 1.0 for row in first["summaries"])
    assert all(0 <= row["attempts"] <= 3 for row in first["runs"])
    pairs = summarize_pairs(first)
    assert len(pairs) == 2
    assert pairs[0]["tasks"] == 4


def test_report_regenerates_from_raw_matrix(tmp_path: Path) -> None:
    write_suite(tmp_path / "suite")
    matrix = tmp_path / "matrix.jsonl"
    run_matrix(
        tmp_path / "suite",
        matrix,
        models=["mock/weak", "mock/strong"],
        repetitions=1,
        requests_per_hour=100,
    )
    replay = tmp_path / "replay.json"
    payload = run_replay(
        read_records(matrix),
        budgets=(25, 50),
        suite_root=tmp_path / "suite",
    )
    save_replay(payload, replay)
    result = build_report(
        matrix,
        tmp_path / "analysis",
        replay_path=replay,
        report_path=tmp_path / "report.md",
        suite_root=tmp_path / "suite",
        budgets=(25, 50),
    )
    assert result["synthetic"] is True
    assert result["records"] == 60
    assert (tmp_path / "analysis" / "part11_primary_ci.csv").exists()
    assert (tmp_path / "analysis" / "part11_ops_vs_best_single.svg").exists()
    assert "PART_11 evaluation report" in (tmp_path / "report.md").read_text(encoding="utf-8")
    manifest = json.loads((tmp_path / "analysis" / "part11_report_manifest.json").read_text())
    assert manifest["primary"]
