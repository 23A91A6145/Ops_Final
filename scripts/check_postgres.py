#!/usr/bin/env python3
"""PostgreSQL migration smoke check (NOT application runtime support).

Runs Alembic upgrade/downgrade/upgrade against a disposable PostgreSQL database and verifies
that the P06 entity tables are created. The application runtime remains SQLite-only by
project decision; see docs/architecture/DATABASE_ARCHITECTURE_DECISION.md.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

from sqlalchemy import create_engine, inspect
from sqlalchemy.engine import make_url

ROOT = Path(__file__).resolve().parent.parent
HEAD_REVISION = "0003_optimizer_evaluations"
REQUIRED_TABLES = (
    "projects",
    "organizations",
    "sessions",
    "checkpoints",
    "tasks",
    "optimizer_evaluations",
    "optimizer_evaluation_results",
)


def _database_url() -> str:
    url = (
        os.environ.get("OPS_TEST_POSTGRES_URL", "").strip()
        or os.environ.get("OPS_DATABASE_URL", "").strip()
    )
    if not url:
        raise SystemExit("set OPS_TEST_POSTGRES_URL or OPS_DATABASE_URL to a PostgreSQL URL")
    if not url.startswith("postgresql"):
        raise SystemExit("PostgreSQL migration smoke requires a postgresql:// URL")
    return url


def _run_alembic(args: list[str], database_url: str) -> str:
    env = {**os.environ, "OPS_DATABASE_URL": database_url}
    result = subprocess.run(
        [sys.executable, "-m", "alembic", *args],
        cwd=ROOT,
        env=env,
        check=False,
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        raise SystemExit(
            f"alembic {' '.join(args)} failed ({result.returncode}):\n"
            f"{result.stdout}\n{result.stderr}"
        )
    return (result.stdout + result.stderr).strip()


def _current_revision() -> str:
    env = {**os.environ, "OPS_DATABASE_URL": _database_url()}
    result = subprocess.run(
        [sys.executable, "-m", "alembic", "current"],
        cwd=ROOT,
        env=env,
        check=False,
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        raise SystemExit(f"alembic current failed: {result.stdout}\n{result.stderr}")
    output = (result.stdout + result.stderr).strip()
    for line in output.splitlines():
        if HEAD_REVISION in line:
            return HEAD_REVISION
    raise SystemExit(f"expected head revision {HEAD_REVISION}, got: {output}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", type=Path, default=None)
    args = parser.parse_args()

    database_url = _database_url()
    safe_url = make_url(database_url).render_as_string(hide_password=True)
    steps: list[dict[str, str]] = []
    for label, command in (
        ("upgrade_head", ["upgrade", "head"]),
        ("downgrade_base", ["downgrade", "base"]),
        ("upgrade_head_again", ["upgrade", "head"]),
    ):
        output = _run_alembic(command, database_url)
        steps.append(
            {
                "step": label,
                "command": f"alembic {' '.join(command)}",
                "tail": output[-400:],
            }
        )

    revision = _current_revision()
    engine = create_engine(database_url)
    try:
        names = set(inspect(engine).get_table_names())
    finally:
        engine.dispose()
    missing = [table for table in REQUIRED_TABLES if table not in names]
    if missing:
        raise SystemExit(f"PostgreSQL migration smoke missing tables: {', '.join(missing)}")

    report: dict[str, Any] = {
        "ok": True,
        "mode": "migration_smoke_only",
        "runtime_supported": False,
        "database": safe_url,
        "revision": revision,
        "tables_checked": list(REQUIRED_TABLES),
        "steps": steps,
        "note": (
            "Proves Alembic migrations execute on PostgreSQL only; application runtime "
            "remains SQLite-only per DATABASE_ARCHITECTURE_DECISION.md."
        ),
    }
    if args.report is not None:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
