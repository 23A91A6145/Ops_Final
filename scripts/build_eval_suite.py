from __future__ import annotations

import argparse
import json
from pathlib import Path

from ops.eval.suite import write_suite


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate the frozen PART_11 task suite.")
    parser.add_argument("--root", default="eval/tasks")
    args = parser.parse_args()
    path = write_suite(Path(args.root))
    print(json.dumps({"manifest": str(path)}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
