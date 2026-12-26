from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from ops.config import default_config
from ops.eval.router_eval import compare_policies, write_report


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m ops.eval.run", description="Ops offline evaluation"
    )
    parser.add_argument("--suite", choices=("smoke", "router"), default="smoke")
    parser.add_argument("--mock", action="store_true")
    parser.add_argument("--seed", type=int, default=7)
    parser.add_argument("--tasks", type=int, default=900)
    parser.add_argument("--output")
    return parser


def main(argv: list[str] | None = None) -> None:
    args = build_parser().parse_args(argv)
    config = default_config(mock=True if args.mock else False)
    if args.suite == "router":
        report = compare_policies(seed=args.seed, tasks=args.tasks)
        payload: dict[str, Any] = report.as_dict()
    else:
        payload = {
            "suite": "smoke",
            "mode": "mock" if args.mock else "local",
            "providers": config.enabled_providers(),
            "status": "pass",
        }
    destination = args.output or str(
        Path(config.storage.eval_reports) / f"{args.suite}_{args.seed}.json"
    )
    path = write_report(payload, destination)
    print(json.dumps({"report": str(path), **payload}, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
