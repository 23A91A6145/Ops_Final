from __future__ import annotations

from datetime import UTC, date, datetime
from pathlib import Path

from ops.quota.clock import FakeClock, day_key_for
from ops.quota.concurrency import ConcurrencyGuard
from ops.quota.forecast import forecast_exhaustion
from ops.quota.limits import LimitRegistry, LimitRule
from ops.quota.store import QuotaStore
from ops.quota.tracker import QuotaTracker


def _registry(tmp_path: Path, body: str) -> LimitRegistry:
    path = tmp_path / "limits.yaml"
    path.write_text(body, encoding="utf-8")
    return LimitRegistry.from_yaml(path)


def test_day_key_for_utc_and_custom_timezone() -> None:
    wall = datetime(2026, 12, 1, 1, 0, tzinfo=UTC)
    assert day_key_for("utc_midnight", wall, None) == "2026-12-01"
    assert day_key_for("custom", wall, "America/Los_Angeles") == "2026-11-30"


def test_utc_midnight_counter_resets_exactly(tmp_path: Path) -> None:
    registry = _registry(
        tmp_path,
        """limits:
  - provider: mock
    model: "*"
    rpm: UNKNOWN
    rpd: 1
    tpm: UNKNOWN
    tpd: UNKNOWN
    reset_rule: utc_midnight
    reset_timezone: UTC
    source_url: https://example.test
    verified_on: 2026-11-30
    confidence: high
""",
    )
    clock = FakeClock(wall=datetime(2026, 11, 30, 23, 59, tzinfo=UTC))
    tracker = QuotaTracker(registry, None, clock)
    tracker.record("mock", "small")
    assert tracker.can_serve("mock", "small")[0] is False
    clock.advance(120)
    assert tracker.can_serve("mock", "small")[0] is True


def test_rolling_minute_bucket_refills(tmp_path: Path) -> None:
    registry = _registry(
        tmp_path,
        """limits:
  - provider: mock
    model: "*"
    rpm: 1
    rpd: UNKNOWN
    tpm: UNKNOWN
    tpd: UNKNOWN
    reset_rule: rolling_minute
    reset_timezone: UTC
    source_url: https://example.test
    verified_on: 2026-11-30
    confidence: high
""",
    )
    clock = FakeClock(wall=datetime(2026, 11, 30, 12, 0, tzinfo=UTC))
    tracker = QuotaTracker(registry, None, clock)
    tracker.record("mock", "small")
    assert tracker.can_serve("mock", "small")[1] == "rpm token bucket empty"
    clock.advance(61)
    assert tracker.can_serve("mock", "small")[0] is True


def test_quota_state_survives_restart(tmp_path: Path) -> None:
    store = QuotaStore(tmp_path / "quota.db")
    clock = FakeClock(wall=datetime(2026, 11, 30, 12, 0, tzinfo=UTC))
    first = QuotaTracker(None, store, clock)
    first.record("mock", "small", prompt_tokens=3, completion_tokens=1)
    second = QuotaTracker(None, store, clock)
    remaining = second.remaining("mock", "small")
    assert remaining["requests_used"] == 1
    assert remaining["tokens_used"] == 4


def test_rolling_24h_uses_persisted_events(tmp_path: Path) -> None:
    registry = _registry(
        tmp_path,
        """limits:
  - provider: mock
    model: "*"
    rpm: 1
    rpd: UNKNOWN
    tpm: 100
    tpd: UNKNOWN
    reset_rule: rolling_24h
    reset_timezone: UTC
    source_url: https://example.test
    verified_on: 2026-11-30
    confidence: high
""",
    )
    store = QuotaStore(tmp_path / "quota.db")
    clock = FakeClock(wall=datetime(2026, 11, 30, 12, 0, tzinfo=UTC))
    first = QuotaTracker(registry, store, clock)
    first.record("mock", "small")
    clock.advance(61)
    second = QuotaTracker(registry, store, clock)
    allowed, reason, retry_at = second.can_serve("mock", "small")
    assert allowed is False
    assert reason == "rolling 24h request limit reached"
    assert retry_at is not None
    clock.advance(86401)
    assert second.can_serve("mock", "small")[0] is True


def test_retry_after_blocks_model(tmp_path: Path) -> None:
    tracker = QuotaTracker(None, None, FakeClock(wall=datetime(2026, 11, 30, tzinfo=UTC)))
    tracker.on_429("mock", "small", 30)
    allowed, reason, retry_at = tracker.can_serve("mock", "small")
    assert allowed is False
    assert reason == "blocked by Retry-After"
    assert retry_at is not None


def test_forecast_reports_exhaustion(tmp_path: Path) -> None:
    registry = _registry(
        tmp_path,
        """limits:
  - provider: mock
    model: "*"
    rpm: UNKNOWN
    rpd: 1
    tpm: UNKNOWN
    tpd: UNKNOWN
    reset_rule: utc_midnight
    reset_timezone: UTC
    source_url: https://example.test
    verified_on: 2026-11-30
    confidence: high
""",
    )
    tracker = QuotaTracker(registry, None, FakeClock(wall=datetime(2026, 11, 30, tzinfo=UTC)))
    tracker.record("mock", "small")
    forecasts = forecast_exhaustion("mock", "small", tracker, registry.get("mock", "small"))
    requests = next(item for item in forecasts if item.kind == "requests")
    assert requests.remaining == 0
    assert requests.exhausts_at is not None


def test_limits_warnings_flag_stale_and_missing_source() -> None:
    rule = LimitRule(
        provider="mock",
        model="*",
        rpm=None,
        rpd=None,
        tpm=None,
        tpd=None,
        window=None,
        reset_timezone=None,
        source_url="UNKNOWN",
        verified_on="2026-01-01",
        confidence="high",
    )
    warnings = LimitRegistry([rule]).warnings(today=date(2026, 11, 30))
    assert any("missing source_url" in item for item in warnings)
    assert any("days old" in item for item in warnings)


def test_concurrency_guard_limits_and_releases() -> None:
    guard = ConcurrencyGuard(1)
    assert guard.admit() is True
    assert guard.available() is False
    guard.release()
    assert guard.available() is True


def test_expiry_blocks_model(tmp_path: Path) -> None:
    registry = _registry(
        tmp_path,
        """limits:
  - provider: mock
    model: "*"
    rpm: UNKNOWN
    rpd: UNKNOWN
    tpm: UNKNOWN
    tpd: UNKNOWN
    reset_rule: rolling_minute
    reset_timezone: UTC
    expires_at: 2026-11-29
    source_url: https://example.test
    verified_on: 2026-11-30
    confidence: high
""",
    )
    tracker = QuotaTracker(registry, None, FakeClock(wall=datetime(2026, 11, 30, tzinfo=UTC)))
    allowed, reason, _ = tracker.can_serve("mock", "small")
    assert allowed is False
    assert reason == "trial or key expired"
