from __future__ import annotations

import argparse
import json
from pathlib import Path

from ops.eval.report import build_report
from ops.eval.stats import (
    bca_ci,
    bootstrap_ci,
    holm,
    mcnemar,
    paired_binary,
    wilcoxon,
    write_csv,
    write_markdown,
    write_svg_bar_chart,
)

__all__ = [
    "bca_ci",
    "bootstrap_ci",
    "holm",
    "mcnemar",
    "paired_binary",
    "wilcoxon",
    "write_csv",
    "write_markdown",
    "write_svg_bar_chart",
]


def main() -> int:
    parser = argparse.ArgumentParser(description="Build PART_11 tables and figures from raw data.")
    parser.add_argument("--matrix", default="eval/outcomes/matrix.jsonl")
    parser.add_argument("--replay", default="eval/replay/replay.json")
    parser.add_argument("--analysis", default="eval/analysis")
    parser.add_argument("--report", default="docs/reports/part11.md")
    parser.add_argument("--suite", default="eval/tasks")
    args = parser.parse_args()
    replay = Path(args.replay) if Path(args.replay).exists() else None
    result = build_report(
        Path(args.matrix),
        Path(args.analysis),
        replay_path=replay,
        report_path=Path(args.report),
        suite_root=Path(args.suite),
    )
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
