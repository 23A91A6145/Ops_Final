from __future__ import annotations

import os
import sys
from pathlib import Path


def is_frozen() -> bool:
    """Return True when running from a PyInstaller-style bundle."""
    return bool(getattr(sys, "_MEIPASS", None))


def project_root() -> Path:
    """Return the bundle extraction directory, resource override, or repo root."""
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        return Path(meipass)
    configured = os.environ.get("OPS_RESOURCE_ROOT")
    if configured:
        return Path(configured)
    return Path(__file__).resolve().parents[2]


def resource_path(*parts: str) -> Path:
    """Resolve a bundled resource relative to the project or bundle root."""
    return project_root().joinpath(*parts)
