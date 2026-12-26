from __future__ import annotations

from pathlib import Path

from ops.quota.headers import RateLimitHeaders
from ops.quota.limits import LimitRegistry
from ops.quota.tracker import QuotaTracker


def test_parse_rate_limit_headers() -> None:
    headers = RateLimitHeaders.from_mapping(
        {
            "X-RateLimit-Remaining-Requests": "0",
            "x-ratelimit-reset-requests": "6m0s",
            "Retry-After": "12",
        }
    )
    assert headers.remaining_requests == 0
    assert headers.reset_requests_seconds == 360
    assert headers.retry_after_seconds == 12


def test_tracker_blocks_after_retry_after() -> None:
    tracker = QuotaTracker()
    tracker.record("groq", "m1", headers={"retry-after": "12"}, now=0)
    allowed, reason = tracker.can_use("groq", "m1", now=1)
    assert allowed is False
    assert "blocked" in reason


def test_tracker_enforces_yaml_rpm(tmp_path: Path) -> None:
    path = tmp_path / "limits.yaml"
    path.write_text(
        """limits:
  - provider: groq
    model: "*"
    rpm: 1
    rpd: 10
    source_url: https://example.test
    verified_on: 2026-11-30
    confidence: high
""",
        encoding="utf-8",
    )
    tracker = QuotaTracker(LimitRegistry.from_yaml(path))
    tracker.record("groq", "m1", now=0)
    allowed, reason = tracker.can_use("groq", "m1", now=1)
    assert allowed is False
    assert reason == "rpm token bucket empty"
