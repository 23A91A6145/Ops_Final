from __future__ import annotations

import os
import stat
import sys
import time
from pathlib import Path

import pytest

from ops.config import VerifierConfig
from ops.gateway.rate_limit import MemoryRateLimiter, RateLimitRule
from ops.secrets.store import SecretStore
from ops.verifier.runner import Verifier


@pytest.mark.asyncio
async def test_memory_rate_limiter_evicts_expired_and_bounds_keys() -> None:
    limiter = MemoryRateLimiter(max_keys=5)
    rule = RateLimitRule(name="test", limit=2, window_seconds=0.05)

    for index in range(10):
        allowed, _remaining, _retry = await limiter.check(f"client-{index}", rule)
        assert allowed is True
    assert len(limiter._events) <= 5

    time.sleep(0.08)
    allowed, _remaining, _retry = await limiter.check("fresh-client", rule)
    assert allowed is True
    assert list(limiter._events.keys()) == ["fresh-client"]


def test_secret_store_creates_keystore_files_with_0600_mode(tmp_path: Path) -> None:
    store = SecretStore(tmp_path / "keys", password="strong-test-password")
    store._fallback_set("mock", "sk-test-1234567890")
    store._add_index("mock")

    assert store.file_path.exists()
    assert store.index_path.exists()
    assert stat.S_IMODE(store.file_path.stat().st_mode) == 0o600
    assert stat.S_IMODE(store.index_path.stat().st_mode) == 0o600
    assert store._fallback_get("mock") == "sk-test-1234567890"
    assert "sk-test-1234567890" not in store.file_path.read_text(encoding="utf-8")


@pytest.mark.parametrize(
    "arg",
    [
        "--config=/etc/passwd",
        "--output=../outside.txt",
        "--cache-dir=/tmp/shared",
        "-c=/etc/hosts",
    ],
)
def test_verifier_rejects_flag_embedded_path_traversal(tmp_path: Path, arg: str) -> None:
    config = VerifierConfig.model_validate(
        {
            "allowed_commands": [sys.executable, "pytest"],
            "timeout_seconds": 2.0,
            "max_output_chars": 2000,
        }
    )
    verifier = Verifier(config, logger=lambda event, **fields: None)
    result = verifier.run(tmp_path, [sys.executable, arg], check="test")
    assert result.unavailable is True
    assert result.passed is False
    assert any("traversal" in err or "outside" in err for err in result.errors)


def test_verifier_isolates_tmpdir_per_invocation(tmp_path: Path) -> None:
    config = VerifierConfig.model_validate(
        {
            "allowed_commands": [sys.executable],
            "timeout_seconds": 5.0,
            "max_output_chars": 2000,
        }
    )
    script = tmp_path / "show_tmp.py"
    script.write_text(
        "import os; from pathlib import Path; "
        "t = Path(os.environ['TMPDIR']); "
        "(t / 'ops-isolation-marker.txt').write_text('x'); "
        "print(t)\n",
        encoding="utf-8",
    )
    verifier = Verifier(config, logger=lambda event, **fields: None)
    result = verifier.run(tmp_path, [sys.executable, "show_tmp.py"], check="test")
    assert result.passed is True
    reported = result.raw_tail.strip()
    assert reported
    if result.sandbox_status == "active":
        assert reported == "/tmp"
        assert not Path("/tmp/ops-isolation-marker.txt").exists()
    else:
        assert reported != os.environ.get("TMPDIR", "")
        assert not Path(reported).exists()
