#!/usr/bin/env python3
"""Report environment readiness for Ops without importing the package.

Run before installing or before a demo:

    python scripts/preflight.py
    python scripts/preflight.py --json

It never prints secret values, only SET/MISSING.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import socket
import sys
from dataclasses import asdict, dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

PROVIDER_ENV = {
    "zen": "OPENCODE_API_KEY",
    "groq": "GROQ_API_KEY",
    "gemini": "GEMINI_API_KEY",
    "openrouter": "OPENROUTER_API_KEY",
    "nvidia": "NVIDIA_API_KEY",
    "huggingface": "HF_TOKEN",
    "cerebras": "CEREBRAS_API_KEY",
}

CONFIG_FILES = ("ops.yaml", "limits.yaml", "provider_training.yaml")


@dataclass
class Check:
    name: str
    status: str
    detail: str
    next_step: str = ""


def check_python(version: tuple[int, int, int]) -> Check:
    major, minor, micro = version
    detail = f"{major}.{minor}.{micro}"
    if (major, minor) < (3, 12) or (major, minor) >= (3, 15):
        return Check("python", "FAIL", detail, "Install Python 3.12-3.14")
    return Check("python", "PASS", detail)


def check_disk(path: Path, min_free_mb: int = 2048) -> Check:
    try:
        free_mb = shutil.disk_usage(path).free // (1024 * 1024)
    except OSError as exc:
        return Check("disk", "FAIL", str(exc), "Check the path exists and is readable")
    if free_mb < min_free_mb:
        return Check("disk", "WARN", f"{free_mb} MiB free", f"Free at least {min_free_mb} MiB")
    return Check("disk", "PASS", f"{free_mb} MiB free")


def check_port(host: str, port: int) -> Check:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            sock.bind((host, port))
        except OSError:
            return Check(
                "port",
                "WARN",
                f"{host}:{port} in use",
                "Stop the other process or run: ops status",
            )
    return Check("port", "PASS", f"{host}:{port} free")


def check_env_keys(env: dict[str, str]) -> list[Check]:
    checks: list[Check] = []
    for provider, name in PROVIDER_ENV.items():
        present = bool(env.get(name))
        status = "PASS" if present else "WARN"
        detail = f"{name} {'SET' if present else 'MISSING'}"
        step = "" if present else f"ops keys set {provider} --from-env {name}"
        checks.append(Check(f"key:{provider}", status, detail, step))
    return checks


def check_configs(root: Path) -> list[Check]:
    checks: list[Check] = []
    for name in CONFIG_FILES:
        path = root / name
        if path.is_file():
            checks.append(Check(f"config:{name}", "PASS", str(path)))
        else:
            checks.append(
                Check(
                    f"config:{name}",
                    "WARN",
                    "missing",
                    f"cp {name}.example {name}",
                )
            )
    return checks


def check_venv(root: Path) -> Check:
    venv = root / ".venv"
    if venv.is_dir():
        return Check("venv", "PASS", str(venv))
    return Check("venv", "WARN", "missing", "python3 -m venv .venv")


def collect_checks(root: Path | None = None, env: dict[str, str] | None = None) -> list[Check]:
    root = root or ROOT
    env = dict(os.environ) if env is None else env
    checks = [
        check_python((sys.version_info.major, sys.version_info.minor, sys.version_info.micro)),
        check_venv(root),
        check_disk(root),
        check_port("127.0.0.1", 8787),
    ]
    checks.extend(check_configs(root))
    checks.extend(check_env_keys(env))
    return checks


def _print_table(checks: list[Check]) -> None:
    width = max(len(c.name) for c in checks)
    for check in checks:
        line = f"{check.status:4}  {check.name:<{width}}  {check.detail}"
        if check.next_step:
            line += f"  -> {check.next_step}"
        print(line)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Ops environment preflight")
    parser.add_argument("--json", action="store_true", help="emit JSON")
    parser.add_argument("--root", type=Path, default=ROOT, help="repo root")
    args = parser.parse_args(argv)

    checks = collect_checks(root=args.root)
    if args.json:
        print(json.dumps([asdict(c) for c in checks], indent=2))
    else:
        _print_table(checks)
        failed = sum(1 for c in checks if c.status == "FAIL")
        warned = sum(1 for c in checks if c.status == "WARN")
        print(f"\n{failed} failed, {warned} warnings")
    return 1 if any(c.status == "FAIL" for c in checks) else 0


if __name__ == "__main__":
    raise SystemExit(main())
