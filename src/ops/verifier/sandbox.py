"""Optional OS-level bubblewrap sandbox and POSIX resource-limit helpers."""

from __future__ import annotations

import os
import shutil
import subprocess
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

try:
    import resource
except ImportError:  # pragma: no cover - non-POSIX platforms
    resource = None  # type: ignore[assignment]

_SYSTEM_RO_DIRS = ("/usr", "/bin", "/lib", "/lib64", "/etc/ssl", "/etc/alternatives")


@dataclass(frozen=True)
class ExecutionPolicy:
    """Central fail-closed execution policy for subprocess/verifier runs."""

    sandbox_required: bool = True
    network_access: bool = False
    workspace_access: str = "rw"  # "rw" | "ro"
    cpu_seconds: int = 30
    max_file_bytes: int = 64 * 1024 * 1024
    max_open_files: int = 256
    timeout_seconds: float = 60.0
    sandbox_status: str = "unverified"
    failure_reason: str | None = None


def is_bwrap_available() -> bool:
    """Return True only when bubblewrap is installed and unprivileged namespaces work."""
    bwrap = shutil.which("bwrap")
    if not bwrap:
        return False
    probe = [bwrap, "--ro-bind", "/usr", "/usr", "--ro-bind", "/lib", "/lib"]
    if Path("/lib64").exists():
        probe.extend(["--ro-bind", "/lib64", "/lib64"])
    probe.extend(["--unshare-net", "--die-with-parent", "--", "/usr/bin/true"])
    try:
        completed = subprocess.run(
            probe,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            shell=False,
            timeout=5.0,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return False
    return completed.returncode == 0


def build_bwrap_command(
    argv: Sequence[str],
    *,
    root: str | Path,
    tmp_dir: str | Path,
    allow_network: bool = False,
    workspace_access: str = "rw",
    extra_ro_binds: Sequence[str | Path] = (),
    extra_path_dirs: Sequence[str | Path] = (),
) -> list[str]:
    """Build a restrictive bubblewrap invocation scoped to a single workspace root."""
    bwrap = shutil.which("bwrap") or "bwrap"
    workspace = Path(root).resolve()
    isolated_tmp = Path(tmp_dir).resolve()
    bind_flag = "--ro-bind" if workspace_access == "ro" else "--bind"
    path_parts = [str(Path(item).resolve()) for item in extra_path_dirs if Path(item).exists()]
    path_parts.extend(["/usr/local/bin", "/usr/bin", "/bin"])
    sandbox_path = ":".join(dict.fromkeys(path_parts))
    cmd: list[str] = [
        bwrap,
        "--die-with-parent",
        "--new-session",
        "--unshare-pid",
        "--unshare-ipc",
        "--unshare-uts",
    ]
    if not allow_network:
        cmd.append("--unshare-net")
    for system_dir in _SYSTEM_RO_DIRS:
        if Path(system_dir).exists():
            cmd.extend(["--ro-bind", system_dir, system_dir])
    for extra in extra_ro_binds:
        resolved = Path(extra).resolve()
        if resolved.exists():
            cmd.extend(["--ro-bind", str(resolved), str(resolved)])
    cmd.extend(
        [
            "--proc",
            "/proc",
            "--dev",
            "/dev",
            "--bind",
            str(isolated_tmp),
            "/tmp",
            bind_flag,
            str(workspace),
            str(workspace),
            "--chdir",
            str(workspace),
            "--clearenv",
            "--setenv",
            "PATH",
            sandbox_path,
            "--setenv",
            "HOME",
            "/tmp",
            "--setenv",
            "TMPDIR",
            "/tmp",
            "--setenv",
            "LANG",
            "C.UTF-8",
            "--setenv",
            "CI",
            "1",
            "--setenv",
            "NO_COLOR",
            "1",
            "--setenv",
            "PYTHONIOENCODING",
            "utf-8",
            "--setenv",
            "PYTHONDONTWRITEBYTECODE",
            "1",
            "--",
            *[str(item) for item in argv],
        ]
    )
    return cmd


def make_rlimit_preexec(
    *,
    cpu_seconds: int = 30,
    max_file_bytes: int = 64 * 1024 * 1024,
    max_open_files: int = 256,
) -> Callable[[], None] | None:
    """Return a POSIX preexec_fn setting soft/hard CPU, file-size, and FD limits."""
    if resource is None or os.name != "posix":
        return None
    cpu = max(1, int(cpu_seconds))
    fsize = max(1024, int(max_file_bytes))
    nofile = max(32, int(max_open_files))

    def _apply() -> None:
        resource.setrlimit(resource.RLIMIT_CPU, (cpu, cpu))
        resource.setrlimit(resource.RLIMIT_FSIZE, (fsize, fsize))
        resource.setrlimit(resource.RLIMIT_NOFILE, (nofile, nofile))

    return _apply
