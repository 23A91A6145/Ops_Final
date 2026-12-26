from __future__ import annotations

import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

from ops.verifier.sandbox import (
    build_bwrap_command,
    is_bwrap_available,
    make_rlimit_preexec,
)


def test_build_bwrap_command_enforces_minimal_isolated_profile(tmp_path: Path) -> None:
    workspace = tmp_path / "ws"
    workspace.mkdir()
    scratch = tmp_path / "scratch"
    scratch.mkdir()

    cmd = build_bwrap_command(["/usr/bin/python3", "-V"], root=workspace, tmp_dir=scratch)
    assert "--unshare-net" in cmd
    assert "--unshare-pid" in cmd
    assert "--unshare-ipc" in cmd
    assert "--unshare-uts" in cmd
    assert "--die-with-parent" in cmd
    assert "--clearenv" in cmd
    assert str(workspace.resolve()) in cmd
    assert str(scratch.resolve()) in cmd
    assert "--" in cmd
    assert cmd[-2:] == ["/usr/bin/python3", "-V"]


def test_rlimit_preexec_enforces_file_size_limit(tmp_path: Path) -> None:
    preexec = make_rlimit_preexec(cpu_seconds=5, max_file_bytes=4096, max_open_files=128)
    if preexec is None:
        pytest.skip("POSIX resource limits unavailable")
    target = tmp_path / "big.bin"
    script = f"with open({str(target)!r}, 'wb') as f:\n    f.write(b'x' * 20000)\n    f.flush()\n"
    completed = subprocess.run(
        [sys.executable, "-c", script],
        preexec_fn=preexec,
        capture_output=True,
        text=True,
        timeout=5.0,
        check=False,
    )
    assert completed.returncode != 0


@pytest.mark.skipif(not is_bwrap_available(), reason="bubblewrap namespaces unavailable here")
def test_bwrap_blocks_host_paths_and_network(tmp_path: Path) -> None:
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    secret = tmp_path / "outside-secret.txt"
    secret.write_text("TOP_SECRET", encoding="utf-8")

    with tempfile.TemporaryDirectory(prefix="ops-bwrap-tmp-") as scratch:
        # 1. Workspace file write works.
        write_cmd = build_bwrap_command(
            [
                "/usr/bin/python3",
                "-c",
                "from pathlib import Path; Path('ok.txt').write_text('inside')",
            ],
            root=workspace,
            tmp_dir=scratch,
        )
        ok = subprocess.run(write_cmd, capture_output=True, text=True, timeout=5.0, check=False)
        assert ok.returncode == 0, ok.stderr
        assert (workspace / "ok.txt").read_text(encoding="utf-8") == "inside"

        # 2. Sibling file outside workspace is NOT visible inside sandbox.
        read_cmd = build_bwrap_command(
            [
                "/usr/bin/python3",
                "-c",
                f"from pathlib import Path; print(Path({str(secret)!r}).exists())",
            ],
            root=workspace,
            tmp_dir=scratch,
        )
        hidden = subprocess.run(read_cmd, capture_output=True, text=True, timeout=5.0, check=False)
        assert hidden.returncode == 0, hidden.stderr
        assert hidden.stdout.strip() == "False"

        # 3. External network is unreachable under --unshare-net.
        net_cmd = build_bwrap_command(
            [
                "/usr/bin/python3",
                "-c",
                "import socket; s=socket.socket(); s.settimeout(1); s.connect(('1.1.1.1', 53))",
            ],
            root=workspace,
            tmp_dir=scratch,
        )
        net = subprocess.run(net_cmd, capture_output=True, text=True, timeout=5.0, check=False)
        assert net.returncode != 0
