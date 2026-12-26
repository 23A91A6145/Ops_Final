#!/usr/bin/env python3
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

DESKTOP = Path(__file__).resolve().parents[1]
REPO = DESKTOP.parent


def target_triple() -> str:
    try:
        result = subprocess.run(
            ["rustc", "--print", "host-tuple"],
            capture_output=True,
            text=True,
            check=True,
        )
        value = result.stdout.strip()
        if value:
            return value
    except (OSError, subprocess.CalledProcessError):
        pass
    result = subprocess.run(
        ["rustc", "-Vv"],
        capture_output=True,
        text=True,
        check=True,
    )
    for line in result.stdout.splitlines():
        if line.startswith("host: "):
            return line.split(":", 1)[1].strip()
    raise SystemExit("could not determine the Rust target triple")


def main() -> None:
    try:
        import PyInstaller  # noqa: F401
    except ImportError:
        raise SystemExit("install PyInstaller first: python -m pip install pyinstaller") from None
    work = DESKTOP / "build" / "sidecar"
    if work.exists():
        shutil.rmtree(work)
    command = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        "--onefile",
        "--name",
        "ops",
        "--paths",
        str(REPO / "src"),
        "--add-data",
        f"{REPO / 'web' / 'studio'}{os.pathsep}web/studio",
        "--add-data",
        f"{REPO / 'data_hub'}{os.pathsep}data_hub",
        "--collect-submodules",
        "uvicorn",
        "--collect-submodules",
        "keyring",
        "--collect-submodules",
        "sqlalchemy",
        "--hidden-import",
        "uvicorn.logging",
        "--hidden-import",
        "uvicorn.loops.auto",
        "--hidden-import",
        "uvicorn.protocols.http.auto",
        "--hidden-import",
        "uvicorn.protocols.websockets.auto",
        "--hidden-import",
        "uvicorn.lifespan.on",
        "--distpath",
        str(work),
        "--workpath",
        str(work / "work"),
        "--specpath",
        str(work),
        str(REPO / "src" / "ops" / "cli" / "main.py"),
    ]
    subprocess.run(command, cwd=REPO, check=True)
    triple = target_triple()
    suffix = ".exe" if sys.platform == "win32" else ""
    destination = DESKTOP / "src-tauri" / "binaries" / f"ops-{triple}{suffix}"
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(work / f"ops{suffix}", destination)
    destination.chmod(destination.stat().st_mode | 0o111)
    print(destination)
    print(
        'Add \'"externalBin": ["binaries/ops"]\' under bundle in '
        "src-tauri/tauri.conf.json before packaging."
    )


if __name__ == "__main__":
    main()
