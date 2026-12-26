from __future__ import annotations

import argparse
import json
from pathlib import Path

from ops.eval.matrix import read_records
from ops.eval.replay import run_replay, save_replay


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Replay routing policies over a matrix JSONL file."
    )
    parser.add_argument("--matrix", default="eval/outcomes/matrix.jsonl")
    parser.add_argument("--output", default="eval/replay/replay.json")
    parser.add_argument("--suite", default="eval/tasks")
    parser.add_argument("--seed", type=int, default=20261202)
    parser.add_argument("--deadline-hours", type=float, default=6.0)
    parser.add_argument("--budgets", default="25,50,100,200")
    args = parser.parse_args()
    budgets = tuple(int(item) for item in args.budgets.split(",") if item.strip())
    payload = run_replay(
        read_records(Path(args.matrix)),
        budgets=budgets,
        deadline_hours=args.deadline_hours,
        seed=args.seed,
        suite_root=Path(args.suite),
    )
    path = save_replay(payload, Path(args.output))
    print(json.dumps({"replay": str(path), "summaries": len(payload["summaries"])}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
