"""Regenerate PART_11 tables, figures, and the honest result summary."""

from __future__ import annotations

import json
import os
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from ops.eval.matrix import read_records
from ops.eval.replay import load_replay, run_replay, summarize_pairs
from ops.eval.stats import holm, paired_binary, write_csv, write_markdown, write_svg_bar_chart


def _primary_rows(payload: dict[str, Any], *, seed: int) -> list[dict[str, Any]]:
    pairs = summarize_pairs(payload)
    raw = [paired_binary(item["baseline"], item["treatment"], seed=seed) for item in pairs]
    adjusted = holm([item.p_value for item in raw])
    rows = []
    for pair, result, p_adjusted in zip(pairs, raw, adjusted, strict=True):
        relative = (
            (result.treatment_rate - result.baseline_rate) / result.baseline_rate
            if result.baseline_rate
            else 0.0
        )
        rows.append(
            {
                "budget": pair["budget"],
                "tasks": result.n,
                "baseline_rate": round(result.baseline_rate, 4),
                "ops_rate": round(result.treatment_rate, 4),
                "relative_gain": round(relative, 4),
                "risk_difference": round(result.risk_difference, 4),
                "ci_low": round(result.ci_low, 4),
                "ci_high": round(result.ci_high, 4),
                "p_value": round(result.p_value, 6),
                "p_holm": round(p_adjusted, 6),
                "method": result.method,
                "target_met": relative >= 0.2,
                "significant": p_adjusted < 0.05 and result.ci_low > 0.0,
            }
        )
    return rows


def build_report(
    matrix_path: str | Path,
    analysis_dir: str | Path,
    *,
    replay_path: str | Path | None = None,
    report_path: str | Path = "docs/reports/part11.md",
    suite_root: str | Path = "eval/tasks",
    seed: int = 20261202,
    budgets: tuple[int, ...] = (25, 50, 100, 200),
) -> dict[str, Any]:
    target = Path(analysis_dir)
    target.mkdir(parents=True, exist_ok=True)
    report = Path(report_path)
    figure_link = os.path.relpath(target / "part11_ops_vs_best_single.svg", report.parent)
    curve_link = os.path.relpath(target / "part11_budget_curve_best_single.svg", report.parent)
    records = read_records(matrix_path)
    payload = (
        load_replay(replay_path)
        if replay_path
        else run_replay(records, budgets=budgets, seed=seed, suite_root=suite_root)
    )
    summaries = list(payload["summaries"])
    primary = _primary_rows(payload, seed=seed)
    write_csv(target / "part11_policy_summary.csv", summaries)
    write_csv(target / "part11_primary_ci.csv", primary)
    write_markdown(
        target / "part11_policy_summary.md",
        summaries,
        "PART_11 replay policy summary (synthetic=not a product claim)",
    )
    write_markdown(
        target / "part11_primary_ci.md",
        primary,
        "Primary contrast: Ops full vs pre-registered best-single",
    )
    labels = [f"{row['budget']} best" for row in primary]
    labels.extend(f"{row['budget']} ops" for row in primary)
    values = [float(row["baseline_rate"]) for row in primary]
    values.extend(float(row["ops_rate"]) for row in primary)
    is_synthetic = bool(payload.get("is_synthetic", True))
    caption = (
        "Synthetic pipeline check; not a live benchmark claim. "
        f"n={primary[0]['tasks'] if primary else 0} tasks; budgets={list(budgets)}; "
        "seed=20261202; paired 95% BCa intervals."
    )
    write_svg_bar_chart(
        target / "part11_ops_vs_best_single.svg",
        title="Completion rate: Ops full vs best-single",
        labels=labels,
        values=values,
        caption=caption,
    )
    budgets_values = [float(row["baseline_rate"]) for row in primary]
    write_svg_bar_chart(
        target / "part11_budget_curve_best_single.svg",
        title="Best-single completion rate by request budget",
        labels=[str(row["budget"]) for row in primary],
        values=budgets_values,
        caption=f"n={primary[0]['tasks'] if primary else 0} tasks; budgets={list(budgets)}.",
    )
    generated = datetime.now(UTC).isoformat(timespec="seconds")
    report_lines = [
        "# PART_11 evaluation report",
        "",
        f"Generated: {generated}",
        "",
        f"- Data: {'synthetic pipeline check' if is_synthetic else 'gateway outcomes'}",
        f"- Suite hash: `{payload.get('suite_hash', '')}`",
        f"- Tasks: {primary[0]['tasks'] if primary else 0}",
        f"- Budgets: {', '.join(str(item) for item in budgets)} requests/day",
        f"- Seed: {seed}",
        "",
        "## Primary contrast",
        "",
        "| Budget | Baseline | Ops full | Relative gain | Risk difference 95% CI | p (Holm) |",
        "|---:|---:|---:|---:|---|---:|",
    ]
    for row in primary:
        report_lines.append(
            f"| {row['budget']} | {row['baseline_rate']:.3f} | {row['ops_rate']:.3f} | "
            f"{row['relative_gain']:+.1%} | [{row['ci_low']:+.3f}, {row['ci_high']:+.3f}] | "
            f"{row['p_holm']:.4f} |"
        )
    if primary:
        wins = [row for row in primary if row["target_met"] and row["significant"]]
        mixed = [row for row in primary if row["significant"] and not row["target_met"]]
        if is_synthetic:
            statement = (
                "These are synthetic matrix outcomes for pipeline validation. "
                "They are not a live benchmark result and must not be used in the paper or pitch."
            )
        elif wins:
            statement = (
                "Ops met the pre-registered +20% target with a Holm-adjusted significant result "
                "at one or more budgets. Report the per-budget table, not only the best row."
            )
        elif mixed:
            statement = (
                "Ops showed a statistically detectable difference at one or more budgets but did "
                "not meet the +20% target. The pre-registered outcome is mixed."
            )
        else:
            statement = (
                "Ops did not beat the pre-registered best-single baseline with a significant "
                "gain at the 0.05 level. The pre-registered outcome is no win."
            )
        report_lines.extend(["", statement, ""])
    report_lines.extend(
        [
            "## Replay policy table",
            "",
            "| Budget | Policy | Completed | Rate | Requests | Switches |",
            "|---:|---|---:|---:|---:|---:|",
        ]
    )
    for row in summaries:
        report_lines.append(
            f"| {row['budget']} | {row['policy']} | {row['completed']}/{row['tasks']} | "
            f"{row['completion_rate']:.3f} | {row['attempts']} | {row['switches']} |"
        )
    report_lines.extend(
        [
            "",
            "## Figures",
            "",
            f"- [Ops vs best-single]({figure_link})",
            f"- [Best-single budget curve]({curve_link})",
            "",
            "## Limitations",
            "",
            "The current matrix is mock/synthetic unless `mode=gateway` was used with live "
            "accounts. Replay is task-level and cannot reproduce provider drift, "
            "prompt-specific failures, "
            "or exact quota resets. Treat synthetic results as engineering checks only.",
            "",
        ]
    )
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text("\n".join(report_lines), encoding="utf-8")
    result = {
        "records": len(records),
        "synthetic": is_synthetic,
        "primary": primary,
        "artifacts": {
            "policy_csv": str(target / "part11_policy_summary.csv"),
            "primary_csv": str(target / "part11_primary_ci.csv"),
            "figure": str(target / "part11_ops_vs_best_single.svg"),
            "report": str(report),
        },
    }
    (target / "part11_report_manifest.json").write_text(
        json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return result
