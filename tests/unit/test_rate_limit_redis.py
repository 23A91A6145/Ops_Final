from __future__ import annotations

import os
import uuid

import pytest

from ops.gateway.rate_limit import RateLimiter, RateLimitRule


@pytest.mark.asyncio
async def test_redis_backend_shared_across_limiter_instances() -> None:
    redis_url = os.environ.get("OPS_TEST_REDIS_URL")
    if not redis_url:
        pytest.skip("OPS_TEST_REDIS_URL not set")
    prefix = f"ops-test:{uuid.uuid4().hex}"
    a = RateLimiter(backend="redis", redis_url=redis_url, prefix=prefix)
    b = RateLimiter(backend="redis", redis_url=redis_url, prefix=prefix)
    rule = RateLimitRule(name="test", limit=2, window_seconds=60)
    try:
        ok1, _, _ = await a.check("k", rule)
        ok2, _, _ = await b.check("k", rule)
        ok3, _, retry = await a.check("k", rule)
        assert (ok1, ok2, ok3) == (True, True, False)
        assert retry >= 1
    finally:
        # best-effort cleanup
        client = getattr(a, "_redis_client", None)
        if client is not None:
            keys = []
            async for key in client.scan_iter(match=f"{prefix}*"):
                keys.append(key)
            if keys:
                await client.delete(*keys)
        await a.aclose()
        await b.aclose()
