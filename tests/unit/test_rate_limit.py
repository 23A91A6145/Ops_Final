from __future__ import annotations

import asyncio
from pathlib import Path

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from ops.config import AppConfig, default_config
from ops.gateway.app import create_app
from ops.gateway.rate_limit import RateLimiter, RateLimitRule, RedisRateLimiter
from ops.gateway.state import GatewayState


@pytest.fixture
def rl_config(config: AppConfig) -> AppConfig:
    config.rate_limit.enabled = True
    config.rate_limit.auth_limit = 3
    config.rate_limit.auth_window_seconds = 60.0
    config.rate_limit.workflow_write_limit = 3
    config.rate_limit.workflow_write_window_seconds = 60.0
    config.rate_limit.memory_write_limit = 3
    config.rate_limit.memory_write_window_seconds = 60.0
    config.rate_limit.provider_limit = 2
    config.rate_limit.provider_window_seconds = 60.0
    config.rate_limit.api_read_limit = 100
    config.rate_limit.api_read_window_seconds = 60.0
    config.rate_limit.api_write_limit = 100
    config.rate_limit.api_write_window_seconds = 60.0
    return config


@pytest_asyncio.fixture
async def rl_client(rl_config: AppConfig) -> AsyncClient:
    app = create_app(GatewayState(rl_config))
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as c:
        yield c


async def _signup(c: AsyncClient, email: str = "owner@example.com") -> dict[str, str]:
    resp = await c.post("/v1/ops/auth/signup", json={"email": email, "password": "password12345"})
    assert resp.status_code == 200
    csrf = resp.json()["csrf"]
    return {"x-ops-csrf": csrf}


@pytest.mark.asyncio
async def test_auth_login_rate_limit_returns_429(rl_client: AsyncClient) -> None:
    r = await rl_client.post(
        "/v1/ops/auth/signup", json={"email": "owner@example.com", "password": "password12345"}
    )
    assert r.status_code == 200
    codes = []
    for _ in range(5):
        resp = await rl_client.post(
            "/v1/ops/auth/login",
            json={"email": "owner@example.com", "password": "wrong-password-123"},
        )
        codes.append(resp.status_code)
    assert 429 in codes
    resp = await rl_client.post(
        "/v1/ops/auth/login", json={"email": "owner@example.com", "password": "wrong-password-123"}
    )
    assert resp.status_code == 429
    body = resp.json()
    assert body["error"]["code"] == "rate_limit_exceeded"
    assert resp.headers.get("retry-after")


@pytest.mark.asyncio
async def test_workflow_write_rate_limit_is_enforced(rl_client: AsyncClient) -> None:
    headers = await _signup(rl_client)
    created = 0
    limited = 0
    for i in range(6):
        resp = await rl_client.post(
            "/v1/ops/workflows",
            headers=headers,
            json={"title": f"wf-{i}", "goal": "g", "root": "."},
        )
        if resp.status_code == 200:
            created += 1
        elif resp.status_code == 429:
            limited += 1
            assert resp.json()["error"]["code"] == "rate_limit_exceeded"
        else:
            raise AssertionError(f"unexpected status {resp.status_code}: {resp.text}")
    assert created == 3
    assert limited >= 1


@pytest.mark.asyncio
async def test_memory_write_rate_limit_is_enforced(rl_client: AsyncClient) -> None:
    headers = await _signup(rl_client)
    statuses: list[int] = []
    for i in range(5):
        resp = await rl_client.post(
            "/v1/ops/memory/entries",
            headers=headers,
            json={"root": ".", "content": f"note {i}", "kind": "note", "source": "user"},
        )
        statuses.append(resp.status_code)
    assert statuses.count(200) == 3
    assert 429 in statuses


@pytest.mark.asyncio
async def test_concurrent_workflow_writes_are_rate_limited(rl_client: AsyncClient) -> None:
    headers = await _signup(rl_client)

    async def one(i: int) -> int:
        r = await rl_client.post(
            "/v1/ops/workflows",
            headers=headers,
            json={"title": f"cw-{i}", "goal": "g", "root": "."},
        )
        return r.status_code

    results = await asyncio.gather(*(one(i) for i in range(8)))
    assert results.count(200) <= 3
    assert results.count(429) >= 5
    assert set(results).issubset({200, 429})


@pytest.mark.asyncio
async def test_rate_limit_is_per_ip() -> None:
    limiter = RateLimiter(backend="memory")
    rule = RateLimitRule(name="workflow_write", limit=3, window_seconds=60)
    for _ in range(rule.limit):
        ok, _, _ = await limiter.check("workflow_write:1.2.3.4", rule)
        assert ok
    ok, _, retry = await limiter.check("workflow_write:1.2.3.4", rule)
    assert not ok
    assert retry >= 1
    ok2, _, _ = await limiter.check("workflow_write:5.6.7.8", rule)
    assert ok2


class _FakeRedis:
    def __init__(self) -> None:
        self.counts: dict[str, int] = {}
        self.ttls: dict[str, int] = {}

    async def incr(self, key: str) -> int:
        self.counts[key] = self.counts.get(key, 0) + 1
        return self.counts[key]

    async def expire(self, key: str, ttl: int) -> bool:
        self.ttls[key] = ttl
        return True

    async def ttl(self, key: str) -> int:
        return self.ttls.get(key, -1)


@pytest.mark.asyncio
async def test_redis_backend_enforces_shared_counter_atomically() -> None:
    fake = _FakeRedis()
    backend = RedisRateLimiter(fake, prefix="test")
    rule = RateLimitRule(name="auth", limit=2, window_seconds=30)
    ok1, rem1, _ = await backend.check("user:1", rule)
    ok2, rem2, _ = await backend.check("user:1", rule)
    ok3, rem3, retry = await backend.check("user:1", rule)
    assert (ok1, rem1, ok2, rem2, ok3, rem3) == (True, 1, True, 0, False, 0)
    assert retry >= 1
    # different key still allowed
    ok_other, _, _ = await backend.check("user:2", rule)
    assert ok_other


@pytest.mark.asyncio
async def test_shared_redis_backend_blocks_across_multiple_app_instances() -> None:
    """Simulates two app instances sharing one Redis backend (logical multi-instance)."""
    fake = _FakeRedis()

    def make_state() -> GatewayState:
        cfg = default_config(mock=True)
        cfg.rate_limit.enabled = True
        cfg.rate_limit.workflow_write_limit = 3
        cfg.rate_limit.workflow_write_window_seconds = 60
        cfg.rate_limit.auth_limit = 100
        cfg.rate_limit.api_read_limit = 1000
        state = GatewayState(cfg)
        state.rate_limiter = RateLimiter(backend="memory")  # replace below
        state.rate_limiter._backend = RedisRateLimiter(fake, prefix="ops:rl")  # type: ignore[attr-defined]
        state.rate_limiter.backend_name = "redis"
        return state

    # two independent app instances/states sharing same fake redis
    import tempfile

    def cfg_for(tmp: Path) -> AppConfig:
        cfg = default_config(mock=True)
        cfg.storage.sqlite = str(tmp / "ops.db")
        cfg.storage.auth = str(tmp / "auth.db")
        cfg.storage.memory = str(tmp / "memory")
        cfg.storage.checkpoints = str(tmp / "checkpoints")
        cfg.storage.uploads = str(tmp / "uploads")
        cfg.storage.index = str(tmp / "index.sqlite")
        cfg.storage.data_hub = str(tmp / "hub.db")
        cfg.storage.router_lab = str(tmp / "router_lab.jsonl")
        cfg.storage.explain_log = str(tmp / "explain.jsonl")
        cfg.storage.bandit_stats = str(tmp / "bandit.json")
        cfg.storage.success_model = str(tmp / "success.json")
        cfg.storage.verification_log = str(tmp / "verify.jsonl")
        cfg.storage.eval_reports = str(tmp / "eval")
        cfg.storage.collector_log = str(tmp / "collector.jsonl")
        cfg.storage.variables = str(tmp / "vars.yaml")
        cfg.storage.research_cache = str(tmp / "research.json")
        cfg.storage.gate = str(tmp / "gate.json")
        cfg.storage.forecast_history = str(tmp / "forecast.jsonl")
        cfg.storage.reports = str(tmp / "reports")
        cfg.storage.priors = str(tmp / "priors.yaml")
        cfg.storage.secret_store = str(tmp / "secrets")
        cfg.storage.metadata_file = str(tmp / "secrets" / "index.json")
        cfg.tasks.workspace_root = str(tmp)
        cfg.auth.pbkdf2_iterations = 1000
        cfg.server.allowed_hosts = ["test"]
        cfg.rate_limit.enabled = True
        cfg.rate_limit.workflow_write_limit = 3
        cfg.rate_limit.workflow_write_window_seconds = 60
        cfg.rate_limit.auth_limit = 100
        cfg.rate_limit.api_read_limit = 1000
        return cfg

    # Realistic multi-instance shape: shared DB/auth storage + shared rate-limit backend.
    shared_tmp = Path(tempfile.mkdtemp(prefix="ops-rl-shared-"))
    cfg1 = cfg_for(shared_tmp)
    cfg2 = cfg_for(shared_tmp)
    s1 = GatewayState(cfg1)
    s2 = GatewayState(cfg2)
    shared = RedisRateLimiter(fake, prefix="ops:rl")
    s1.rate_limiter = RateLimiter(backend="memory")
    s1.rate_limiter._backend = shared  # type: ignore[attr-defined]
    s1.rate_limiter.backend_name = "redis"
    s2.rate_limiter = RateLimiter(backend="memory")
    s2.rate_limiter._backend = shared  # type: ignore[attr-defined]
    s2.rate_limiter.backend_name = "redis"

    app1 = create_app(s1)
    app2 = create_app(s2)
    async with (
        AsyncClient(transport=ASGITransport(app=app1), base_url="http://test") as c1,
        AsyncClient(transport=ASGITransport(app=app2), base_url="http://test") as c2,
    ):
        signup = await c1.post(
            "/v1/ops/auth/signup",
            json={"email": "owner@example.com", "password": "password12345"},
        )
        assert signup.status_code == 200
        csrf = signup.json()["csrf"]
        headers = {"x-ops-csrf": csrf}
        cookie = signup.cookies.get("ops_session")
        assert cookie
        c2.cookies.set("ops_session", cookie)
        statuses = []
        for i, client in enumerate([c1, c2, c1, c2, c1]):
            r = await client.post(
                "/v1/ops/workflows",
                headers=headers,
                json={"title": f"w{i}", "goal": "g", "root": "."},
            )
            statuses.append(r.status_code)
    assert statuses.count(200) == 3
    assert statuses.count(429) == 2


@pytest.mark.asyncio
async def test_rate_limit_backend_unavailable_returns_503_when_fail_closed(
    tmp_path: Path,
) -> None:
    class Broken:
        async def check(self, key: str, rule: RateLimitRule) -> tuple[bool, int, int]:
            raise RuntimeError("boom")

        async def reset(self) -> None:
            return None

    cfg = default_config(mock=True)
    cfg.storage.sqlite = str(tmp_path / "ops.db")
    cfg.storage.auth = str(tmp_path / "auth.db")
    cfg.storage.memory = str(tmp_path / "memory")
    cfg.storage.checkpoints = str(tmp_path / "checkpoints")
    cfg.storage.uploads = str(tmp_path / "uploads")
    cfg.storage.index = str(tmp_path / "index.sqlite")
    cfg.storage.data_hub = str(tmp_path / "hub.db")
    cfg.storage.router_lab = str(tmp_path / "router_lab.jsonl")
    cfg.storage.explain_log = str(tmp_path / "explain.jsonl")
    cfg.storage.bandit_stats = str(tmp_path / "bandit.json")
    cfg.storage.success_model = str(tmp_path / "success.json")
    cfg.storage.verification_log = str(tmp_path / "verify.jsonl")
    cfg.storage.eval_reports = str(tmp_path / "eval")
    cfg.storage.collector_log = str(tmp_path / "collector.jsonl")
    cfg.storage.variables = str(tmp_path / "vars.yaml")
    cfg.storage.research_cache = str(tmp_path / "research.json")
    cfg.storage.gate = str(tmp_path / "gate.json")
    cfg.storage.forecast_history = str(tmp_path / "forecast.jsonl")
    cfg.storage.reports = str(tmp_path / "reports")
    cfg.storage.priors = str(tmp_path / "priors.yaml")
    cfg.storage.secret_store = str(tmp_path / "secrets")
    cfg.storage.metadata_file = str(tmp_path / "secrets" / "index.json")
    cfg.tasks.workspace_root = str(tmp_path)
    cfg.rate_limit.enabled = True
    cfg.rate_limit.auth_limit = 100
    cfg.rate_limit.api_read_limit = 1000
    cfg.rate_limit.workflow_write_limit = 10
    cfg.server.allowed_hosts = ["test"]
    cfg.auth.pbkdf2_iterations = 1000
    state = GatewayState(cfg)
    app = create_app(state)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        signup = await c.post(
            "/v1/ops/auth/signup",
            json={"email": "owner@example.com", "password": "password12345"},
        )
        assert signup.status_code == 200
        csrf = signup.json()["csrf"]
        state.rate_limiter._backend = Broken()  # type: ignore[attr-defined]
        r = await c.post(
            "/v1/ops/workflows",
            headers={"x-ops-csrf": csrf},
            json={"title": "x", "goal": "g", "root": "."},
        )
        assert r.status_code == 503
        assert r.json()["error"]["code"] == "rate_limit_backend_unavailable"


def test_rate_limit_config_rejects_redis_without_url(config: AppConfig) -> None:
    from pydantic import ValidationError

    data = config.model_dump()
    data["rate_limit"]["backend"] = "redis"
    data["rate_limit"]["redis_url"] = None
    with pytest.raises(ValidationError):
        AppConfig.model_validate(data)
