from __future__ import annotations

import os
import platform
import subprocess
import sys
from typing import Any

from ops import __version__
from ops.paths import is_frozen, project_root


def build_info() -> dict[str, Any]:
    return {
        "version": __version__,
        "python": sys.version.split()[0],
        "platform": platform.platform(),
        "commit": _commit(),
        "build_date": _build_date(),
    }


def _commit() -> str:
    configured = os.environ.get("OPS_BUILD_COMMIT")
    if configured:
        return configured
    value = _git(["rev-parse", "HEAD"])
    return value or "unknown"


def _build_date() -> str:
    configured = os.environ.get("OPS_BUILD_DATE")
    if configured:
        return configured
    value = _git(["show", "-s", "--format=%cI", "HEAD"])
    return value or "unknown"


def _git(arguments: list[str]) -> str | None:
    if is_frozen():
        return None
    root = project_root()
    try:
        result = subprocess.run(
            ["git", "-C", str(root), *arguments],
            capture_output=True,
            text=True,
            timeout=3,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    value = (result.stdout or "").strip()
    return value if result.returncode == 0 and value else None
