from __future__ import annotations

import asyncio
import math
import time
from dataclasses import dataclass
from typing import Any, Protocol

from fastapi import Request


@dataclass(frozen=True)
class RateLimitRule:
    name: str
    limit: int
    window_seconds: float


class RateLimitBackend(Protocol):
    async def check(self, key: str, rule: RateLimitRule) -> tuple[bool, int, int]: ...

    async def reset(self) -> None: ...


class MemoryRateLimiter:
    """In-process fixed-window limiter.

    Suitable for single-process local/dev use. Not shared across workers or
    instances; use a shared backend (for example Redis) for distributed enforcement.
    """

    def __init__(self, *, max_keys: int = 10_000) -> None:
        self.max_keys = max(1, int(max_keys))
        self._events: dict[str, list[float]] = {}
        self._lock = asyncio.Lock()

    async def check(self, key: str, rule: RateLimitRule) -> tuple[bool, int, int]:
        now = time.monotonic()
        cutoff = now - rule.window_seconds
        async with self._lock:
            stale = [
                existing
                for existing, stamps in self._events.items()
                if not stamps or stamps[-1] <= cutoff
            ]
            for existing in stale:
                del self._events[existing]
            kept = [stamp for stamp in self._events.get(key, []) if stamp > cutoff]
            if len(kept) >= rule.limit:
                retry_after = max(1, int(math.ceil(rule.window_seconds - (now - kept[0]))))
                self._events[key] = kept
                return False, 0, retry_after
            if key not in self._events and len(self._events) >= self.max_keys:
                oldest_key = min(self._events, key=lambda item: self._events[item][-1])
                del self._events[oldest_key]
            kept.append(now)
            self._events[key] = kept
            remaining = max(0, rule.limit - len(kept))
            return True, remaining, 0

    async def reset(self) -> None:
        async with self._lock:
            self._events.clear()


class RedisRateLimiter:
    """Fixed-window limiter using Redis atomic increments.

    Requires a shared Redis service reachable by all app instances. This provides
    cross-process/shared-counter enforcement when configured correctly.
    """

    def __init__(self, client: Any, *, prefix: str = "ops:rl") -> None:
        self._client = client
        self._prefix = prefix

    def _key(self, key: str, rule: RateLimitRule) -> str:
        window_id = int(time.time() // rule.window_seconds)
        return f"{self._prefix}:{rule.name}:{key}:{window_id}"

    async def check(self, key: str, rule: RateLimitRule) -> tuple[bool, int, int]:
        redis_key = self._key(key, rule)
        count = int(await self._client.incr(redis_key))
        if count == 1:
            await self._client.expire(redis_key, int(math.ceil(rule.window_seconds)) + 1)
        remaining = max(0, rule.limit - count)
        if count > rule.limit:
            ttl = await self._client.ttl(redis_key)
            retry_after = (
                int(ttl)
                if isinstance(ttl, int) and ttl > 0
                else int(math.ceil(rule.window_seconds))
            )
            return False, 0, max(1, retry_after)
        ttl = await self._client.ttl(redis_key)
        retry_after = int(ttl) if isinstance(ttl, int) and ttl > 0 else 0
        _ = retry_after
        return True, remaining, 0

    async def reset(self) -> None:
        # No global reset; keys expire naturally. Used only by local tests.
        return None


class RateLimiter:
    """Facade that selects a backend.

    Default is in-process memory. Redis backend is optional and only active when
    configured and the redis client package/service are available.
    """

    def __init__(
        self,
        *,
        backend: str = "memory",
        redis_url: str | None = None,
        prefix: str = "ops:rl",
        fail_open: bool = False,
    ) -> None:
        self.backend_name = backend
        self.fail_open = fail_open
        self._backend: RateLimitBackend = MemoryRateLimiter()
        self._redis_client: Any = None
        if backend == "redis":
            if not redis_url:
                raise ValueError("rate_limit.redis_url is required when backend=redis")
            try:
                from redis.asyncio import Redis
            except Exception as exc:  # noqa: BLE001
                raise RuntimeError(
                    "redis backend requested but redis package is not installed"
                ) from exc
            self._redis_client = Redis.from_url(redis_url, decode_responses=False)
            self._backend = RedisRateLimiter(self._redis_client, prefix=prefix)
        elif backend != "memory":
            raise ValueError(f"unsupported rate limit backend: {backend}")

    async def check(self, key: str, rule: RateLimitRule) -> tuple[bool, int, int]:
        try:
            return await self._backend.check(key, rule)
        except Exception:
            if self.fail_open:
                return True, rule.limit, 0
            raise

    async def reset(self) -> None:
        await self._backend.reset()

    async def aclose(self) -> None:
        client = self._redis_client
        if client is not None:
            close = getattr(client, "aclose", None) or getattr(client, "close", None)
            if close is not None:
                result = close()
                if asyncio.iscoroutine(result):
                    await result


def client_ip(request: Request, *, trust_x_forwarded_for: bool = False) -> str:
    if trust_x_forwarded_for:
        forwarded = request.headers.get("x-forwarded-for", "")
        if forwarded:
            first = forwarded.split(",")[0].strip()
            if first:
                return first
    if request.client and request.client.host:
        return request.client.host
    return "unknown"


def bucket_for(path: str, method: str) -> str | None:
    m = method.upper()
    if path in {
        "/v1/ops/auth/login",
        "/v1/ops/auth/signup",
        "/v1/ops/auth/recover",
        "/v1/ops/auth/reset",
    }:
        return "auth"
    if path.startswith("/v1/ops/auth/"):
        return "auth_sensitive"
    if m == "POST" and path == "/v1/chat/completions":
        return "provider"
    if m == "POST" and path == "/v1/ops/studio/router/compare":
        return "provider"
    if path.startswith("/v1/ops/workflows"):
        return "workflow_write" if m != "GET" else "workflow_read"
    if path.startswith("/v1/ops/memory"):
        return "memory_write" if m != "GET" else "memory_read"
    if path.startswith("/v1/ops/workspace/"):
        return "workspace_write" if m != "GET" else "workspace_read"
    if path.startswith("/v1/ops/") or path.startswith("/api/v1/") or path.startswith("/v1/"):
        return "api_write" if m not in {"GET", "HEAD", "OPTIONS"} else "api_read"
    return None
