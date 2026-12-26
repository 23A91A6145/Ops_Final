from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from ops.quota.clock import Clock, SystemClock, day_key_for
from ops.quota.concurrency import ConcurrencyGuard
from ops.quota.headers import RateLimitHeaders
from ops.quota.limits import LimitRegistry, LimitRule, parse_date
from ops.quota.store import QuotaStore


@dataclass
class UsageState:
    provider: str
    model: str
    minute_start: float
    minute_requests: int = 0
    day_key: str = ""
    daily_requests: int = 0
    request_tokens: float = 0.0
    token_tokens: float = 0.0
    last_refill: float = 0.0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    blocked_until: float = 0.0
    expires_at: float | None = None
    header_remaining_requests: int | None = None
    header_reset_at: float | None = None
    updated_at: float = 0.0

    @property
    def scope_key(self) -> str:
        return f"{self.provider}|{self.model}"

    def as_dict(self) -> dict[str, Any]:
        return {
            "scope_key": self.scope_key,
            "provider": self.provider,
            "model": self.model,
            "minute_start": self.minute_start,
            "minute_requests": self.minute_requests,
            "day_key": self.day_key,
            "daily_requests": self.daily_requests,
            "request_tokens": self.request_tokens,
            "token_tokens": self.token_tokens,
            "last_refill": self.last_refill,
            "prompt_tokens": self.prompt_tokens,
            "completion_tokens": self.completion_tokens,
            "blocked_until": self.blocked_until,
            "expires_at": self.expires_at,
            "header_remaining_requests": self.header_remaining_requests,
            "header_reset_at": self.header_reset_at,
            "updated_at": self.updated_at,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> UsageState:
        return cls(
            provider=str(data["provider"]),
            model=str(data["model"]),
            minute_start=float(data.get("minute_start") or 0.0),
            minute_requests=max(0, int(data.get("minute_requests") or 0)),
            day_key=str(data.get("day_key") or ""),
            daily_requests=max(0, int(data.get("daily_requests") or 0)),
            request_tokens=max(0.0, float(data.get("request_tokens") or 0.0)),
            token_tokens=max(0.0, float(data.get("token_tokens") or 0.0)),
            last_refill=float(data.get("last_refill") or 0.0),
            prompt_tokens=max(0, int(data.get("prompt_tokens") or 0)),
            completion_tokens=max(0, int(data.get("completion_tokens") or 0)),
            blocked_until=max(0.0, float(data.get("blocked_until") or 0.0)),
            expires_at=(float(data["expires_at"]) if data.get("expires_at") is not None else None),
            header_remaining_requests=(
                int(data["header_remaining_requests"])
                if data.get("header_remaining_requests") is not None
                else None
            ),
            header_reset_at=(
                float(data["header_reset_at"]) if data.get("header_reset_at") is not None else None
            ),
            updated_at=float(data.get("updated_at") or 0.0),
        )


class QuotaTracker:
    def __init__(
        self,
        registry: LimitRegistry | None = None,
        store: QuotaStore | None = None,
        clock: Clock | None = None,
    ) -> None:
        self.registry = registry or LimitRegistry([])
        self.store = store
        self.clock = clock or SystemClock()
        self.states: dict[str, UsageState] = {}
        self._guards: dict[str, ConcurrencyGuard] = {}

    def _wall(self, now: float | None) -> datetime:
        if now is not None:
            return datetime.fromtimestamp(now, tz=UTC)
        return self.clock.wall_utc()

    def _monotonic(self, now: float | None) -> float:
        return self.clock.monotonic() if now is None else now

    def _rule(self, provider: str, model: str) -> LimitRule | None:
        return self.registry.get(provider, model) or self.registry.get(provider, "*")

    def _state(self, provider: str, model: str) -> UsageState:
        scope = f"{provider}|{model}"
        if scope in self.states:
            return self.states[scope]
        persisted = self.store.load(scope) if self.store else None
        state = (
            UsageState.from_dict(persisted)
            if persisted
            else UsageState(
                provider=provider,
                model=model,
                minute_start=self._monotonic(None),
                last_refill=self._monotonic(None),
            )
        )
        self.states[scope] = state
        return state

    def _refresh(
        self,
        state: UsageState,
        rule: LimitRule | None,
        wall: datetime,
        mono: float,
    ) -> None:
        reset_rule = rule.reset_rule if rule else "rolling_minute"
        expected_day = day_key_for(reset_rule, wall, rule.reset_timezone if rule else None)
        if state.day_key and state.day_key != expected_day:
            state.day_key = expected_day
            state.daily_requests = 0
            state.prompt_tokens = 0
            state.completion_tokens = 0
        if not state.day_key:
            state.day_key = expected_day
        if mono - state.minute_start >= 60.0:
            state.minute_start = mono
            state.minute_requests = 0
        if state.header_reset_at is not None and state.header_reset_at <= wall.timestamp():
            state.header_remaining_requests = None
            state.header_reset_at = None
        if reset_rule == "rolling_minute" and rule:
            elapsed = max(0.0, mono - state.last_refill)
            if rule.rpm:
                rate = rule.rpm / 60.0
                state.request_tokens = min(float(rule.rpm), state.request_tokens + elapsed * rate)
            if rule.tpm:
                rate = rule.tpm / 60.0
                state.token_tokens = min(float(rule.tpm), state.token_tokens + elapsed * rate)
            state.last_refill = mono
        state.updated_at = wall.timestamp()

    def _guard(self, provider: str, model: str, rule: LimitRule | None) -> ConcurrencyGuard:
        scope = f"{provider}|{model}"
        guard = self._guards.get(scope)
        if guard is None:
            guard = ConcurrencyGuard(rule.concurrency if rule else None)
            self._guards[scope] = guard
        return guard

    def _expired(self, rule: LimitRule | None, wall: datetime) -> bool:
        if not rule or not rule.expires_at:
            return False
        expiry = parse_date(rule.expires_at)
        return expiry is not None and expiry < wall.date()

    def can_serve(
        self,
        provider: str,
        model: str,
        est_tokens: int = 0,
        *,
        now: float | None = None,
    ) -> tuple[bool, str, float | None]:
        wall = self._wall(now)
        mono = self._monotonic(now)
        rule = self._rule(provider, model)
        state = self._state(provider, model)
        self._refresh(state, rule, wall, mono)
        if self._expired(rule, wall):
            return False, "trial or key expired", None
        if state.blocked_until > wall.timestamp():
            return False, "blocked by Retry-After", state.blocked_until
        if state.header_remaining_requests is not None and state.header_remaining_requests <= 0:
            if state.header_reset_at and state.header_reset_at > wall.timestamp():
                return False, "upstream reported no requests left", state.header_reset_at
        if not self._guard(provider, model, rule).available():
            return False, "concurrency limit reached", None

        retry_at: float | None = None
        if rule:
            if rule.rpm:
                if rule.reset_rule == "rolling_minute":
                    if state.request_tokens < 1:
                        retry_at = self._wall_epoch(wall, mono, state.last_refill + 60 / rule.rpm)
                        return False, "rpm token bucket empty", retry_at
                elif state.minute_requests >= rule.rpm:
                    retry_at = self._wall_epoch(wall, mono, state.minute_start + 60)
                    return False, "rpm limit reached", retry_at
            if rule.tpm and rule.reset_rule == "rolling_minute":
                if state.token_tokens < est_tokens:
                    refill_time = max(0, est_tokens - state.token_tokens) / (rule.tpm / 60)
                    retry_at = self._wall_epoch(wall, mono, state.last_refill + refill_time)
                    return False, "tpm token bucket empty", retry_at
            if rule.rpd and state.daily_requests >= rule.rpd:
                return False, "rpd limit reached", self._next_reset(wall, rule)
            if rule.tpd and state.prompt_tokens + state.completion_tokens >= rule.tpd:
                return False, "tpd limit reached", self._next_reset(wall, rule)
            if rule.reset_rule == "rolling_24h" and self.store:
                since = mono - 86400.0
                events = self.store.events_since(provider, model, since)
                requests = sum(int(event.get("request_count") or 0) for event in events)
                tokens = sum(int(event.get("tokens") or 0) for event in events)
                oldest = min((float(event["occurred_at"]) for event in events), default=mono)
                if rule.rpm and requests >= rule.rpm:
                    retry_at = self._wall_epoch(wall, mono, oldest + 86400)
                    return False, "rolling 24h request limit reached", retry_at
                if rule.tpm and tokens >= rule.tpm:
                    retry_at = self._wall_epoch(wall, mono, oldest + 86400)
                    return False, "rolling 24h token limit reached", retry_at
        return True, "available", retry_at

    def _wall_epoch(self, wall: datetime, mono: float, target_mono: float) -> float:
        return wall.timestamp() + max(0.0, target_mono - mono)

    def _next_reset(self, wall: datetime, rule: LimitRule) -> float | None:
        if rule.reset_rule == "custom" and rule.reset_timezone:
            try:
                from zoneinfo import ZoneInfo

                local = wall.astimezone(ZoneInfo(rule.reset_timezone))
                next_day = local.date().toordinal() + 1
                return (
                    datetime.fromordinal(next_day)
                    .replace(tzinfo=ZoneInfo(rule.reset_timezone))
                    .timestamp()
                )
            except Exception:
                return None
        next_day = wall.date().toordinal() + 1
        return datetime.fromordinal(next_day).replace(tzinfo=UTC).timestamp()

    def can_use(
        self,
        provider: str,
        model: str,
        *,
        now: float | None = None,
    ) -> tuple[bool, str]:
        allowed, reason, _ = self.can_serve(provider, model, 0, now=now)
        return allowed, reason

    def admit(self, provider: str, model: str) -> bool:
        rule = self._rule(provider, model)
        return self._guard(provider, model, rule).admit()

    def release(self, provider: str, model: str) -> None:
        rule = self._rule(provider, model)
        self._guard(provider, model, rule).release()

    def record(
        self,
        provider: str,
        model: str,
        *,
        prompt_tokens: int = 0,
        completion_tokens: int = 0,
        headers: Mapping[str, str] | None = None,
        now: float | None = None,
    ) -> None:
        self.record_usage(
            provider,
            model,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            headers=headers,
            now=now,
        )

    def record_usage(
        self,
        provider: str,
        model: str,
        *,
        prompt_tokens: int = 0,
        completion_tokens: int = 0,
        headers: Mapping[str, str] | None = None,
        now: float | None = None,
    ) -> None:
        wall = self._wall(now)
        mono = self._monotonic(now)
        rule = self._rule(provider, model)
        state = self._state(provider, model)
        self._refresh(state, rule, wall, mono)
        tokens = max(0, prompt_tokens + completion_tokens)
        if rule and rule.reset_rule == "rolling_minute":
            state.request_tokens = max(0.0, state.request_tokens - 1)
            state.token_tokens = max(0.0, state.token_tokens - tokens)
        state.minute_requests += 1
        state.daily_requests += 1
        state.prompt_tokens += max(0, prompt_tokens)
        state.completion_tokens += max(0, completion_tokens)
        limits = RateLimitHeaders.from_mapping(headers)
        if limits.remaining_requests is not None:
            state.header_remaining_requests = limits.remaining_requests
        if limits.reset_requests_seconds is not None:
            state.header_reset_at = wall.timestamp() + limits.reset_requests_seconds
        if limits.retry_after_seconds is not None:
            until = wall.timestamp() + limits.retry_after_seconds
            state.blocked_until = max(state.blocked_until, until)
        if self.store:
            self.store.add_event(
                provider,
                model,
                occurred_at=mono,
                tokens=tokens,
                requests=1,
            )
        self._save(state)

    def update_from_headers(
        self,
        provider: str,
        headers: Mapping[str, str],
        *,
        model: str = "*",
        now: float | None = None,
    ) -> None:
        state = self._state(provider, model)
        limits = RateLimitHeaders.from_mapping(headers)
        wall = self._wall(now)
        if limits.remaining_requests is not None:
            if state.header_remaining_requests is not None:
                state.header_remaining_requests = min(
                    state.header_remaining_requests, limits.remaining_requests
                )
            else:
                state.header_remaining_requests = limits.remaining_requests
        if limits.reset_requests_seconds is not None:
            state.header_reset_at = wall.timestamp() + limits.reset_requests_seconds
        if limits.retry_after_seconds is not None:
            until = wall.timestamp() + limits.retry_after_seconds
            state.blocked_until = max(state.blocked_until, until)
        self._save(state)

    def on_429(
        self,
        provider: str,
        model: str,
        retry_after: float | None = None,
        *,
        now: float | None = None,
    ) -> None:
        state = self._state(provider, model)
        seconds = max(0.0, retry_after if retry_after is not None else 60.0)
        wall = self._wall(now)
        state.blocked_until = max(state.blocked_until, wall.timestamp() + seconds)
        self._save(state)

    def block(self, provider: str, model: str, seconds: float, *, now: float | None = None) -> None:
        self.on_429(provider, model, seconds, now=now)

    def remaining(
        self, provider: str, model: str, *, now: float | None = None
    ) -> dict[str, object]:
        wall = self._wall(now)
        mono = self._monotonic(now)
        rule = self._rule(provider, model)
        state = self._state(provider, model)
        self._refresh(state, rule, wall, mono)
        allowed, reason, retry_at = self.can_serve(provider, model, 0, now=now)
        prompt = state.prompt_tokens
        total_tokens = prompt + state.completion_tokens
        return {
            "provider": provider,
            "model": model,
            "available": allowed,
            "reason": reason,
            "retry_at": retry_at,
            "requests_used": state.daily_requests,
            "requests_limit": rule.rpd if rule else None,
            "tokens_used": total_tokens,
            "tokens_limit": rule.tpd if rule else None,
            "next_reset": self._next_reset(wall, rule) if rule else None,
            "prompt_tokens": prompt,
            "completion_tokens": state.completion_tokens,
        }

    def snapshot(self) -> list[dict[str, object]]:
        result: list[dict[str, object]] = []
        for scope, state in sorted(self.states.items()):
            allowed, reason, retry_at = self.can_serve(state.provider, state.model, 0)
            result.append(
                {
                    "provider": state.provider,
                    "model": state.model,
                    "minute_requests": state.minute_requests,
                    "daily_requests": state.daily_requests,
                    "prompt_tokens": state.prompt_tokens,
                    "completion_tokens": state.completion_tokens,
                    "available": allowed,
                    "reason": reason,
                    "retry_at": retry_at,
                    "scope": scope,
                }
            )
        return result

    def _save(self, state: UsageState) -> None:
        self.states[state.scope_key] = state
        if self.store:
            self.store.save(state.as_dict())
