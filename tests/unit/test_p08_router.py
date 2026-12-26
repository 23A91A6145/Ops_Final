from __future__ import annotations

import hashlib
import json
import random
from pathlib import Path

from httpx import AsyncClient

from ops.config import AppConfig, ProviderConfig
from ops.gateway.state import GatewayState
from ops.providers.base import ChatMessage, ChatRequest, ModelInfo
from ops.router.policy import filter_candidates
from ops.router.resilience import CircuitBreaker, backoff_delay


def _chat(model: str = "auto", *, stream: bool = False) -> dict[str, object]:
    return {
        "model": model,
        "messages": [{"role": "user", "content": "Explain one small retry helper."}],
        "stream": stream,
    }


def _capture_sleep() -> tuple[list[float], object]:
    delays: list[float] = []

    async def sleeper(seconds: float) -> None:
        delays.append(seconds)

    return delays, sleeper


def test_backoff_delay_is_bounded_and_honors_retry_after() -> None:
    assert backoff_delay(0, base_seconds=0.25, max_seconds=2.0) == 0.25
    assert backoff_delay(1, base_seconds=0.25, max_seconds=2.0) == 0.5
    assert backoff_delay(10, base_seconds=0.25, max_seconds=2.0) == 2.0
    assert backoff_delay(0, base_seconds=0.25, max_seconds=2.0, retry_after=1.5) == 1.5
    assert (
        backoff_delay(
            0,
            base_seconds=0.25,
            max_seconds=2.0,
            retry_after=99.0,
            retry_after_cap_seconds=5.0,
        )
        == 5.0
    )


def test_circuit_breaker_opens_then_half_opens_after_cooldown() -> None:
    now = [1000.0]
    breaker = CircuitBreaker(
        failure_threshold=2,
        cooldown_seconds=10.0,
        clock=lambda: now[0],
    )
    assert breaker.allow("mock", "mock/strong")
    assert breaker.record_failure("mock", "mock/strong") is False
    assert breaker.record_failure("mock", "mock/strong") is True
    assert breaker.allow("mock", "mock/strong") is False
    snapshot = breaker.snapshot()
    assert snapshot[0]["is_open"] is True
    assert snapshot[0]["failures"] == 2
    assert snapshot[0]["retry_in_seconds"] == 10.0

    now[0] += 10.0
    assert breaker.allow("mock", "mock/strong") is True
    breaker.record_success("mock", "mock/strong")
    assert breaker.allow("mock", "mock/strong") is True
    assert breaker.snapshot() == []


async def test_gateway_retries_server_errors_with_bounded_backoff(
    client: AsyncClient,
    state: GatewayState,
) -> None:
    state.config.router.max_retries = 2
    state.config.router.retry_backoff_seconds = 0.01
    state.config.router.retry_backoff_max_seconds = 0.05
    delays, sleeper = _capture_sleep()
    state.sleeper = sleeper  # type: ignore[assignment]
    mock = state.registry.get("mock")
    mock.fail_queue = ["server", "server"]  # type: ignore[attr-defined]

    response = await client.post("/v1/chat/completions", json=_chat("mock/strong"))
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["ops"]["attempts"] == 3
    assert body["ops"]["retries"] == 2
    assert delays == [0.01, 0.02]
    assert len(mock.failures) == 2  # type: ignore[attr-defined]


async def test_gateway_rate_limit_blocks_for_retry_after_and_switches(
    dual_mock_state: GatewayState,
) -> None:
    from httpx import ASGITransport

    from ops.gateway.app import create_app

    delays, sleeper = _capture_sleep()
    dual_mock_state.sleeper = sleeper
    dual_mock_state.registry.force_mock_error("rate_limit")
    app = create_app(dual_mock_state)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post("/v1/chat/completions", json=_chat())
    assert response.status_code == 200
    body = response.json()
    assert body["ops"]["switches"]
    assert "rate_limit" in body["ops"]["switches"][0]
    assert delays == []
    failed_model = body["ops"]["switches"][0].split(":", 1)[0]
    provider = failed_model.split("/", 1)[0]
    remaining = dual_mock_state.tracker.remaining(provider, failed_model)
    assert remaining["available"] is False
    assert "Retry-After" in str(remaining["reason"])


async def test_gateway_circuit_opens_after_failures_and_recovers(
    client: AsyncClient,
    state: GatewayState,
) -> None:
    now = [1000.0]
    state.breaker.clock = lambda: now[0]
    state.config.router.max_retries = 0
    state.config.router.circuit_failure_threshold = 1
    state.config.router.circuit_cooldown_seconds = 30.0
    state.breaker.failure_threshold = 1
    state.breaker.cooldown_seconds = 30.0
    state.registry.force_mock_error("server")

    first = await client.post("/v1/chat/completions", json=_chat("mock/strong"))
    assert first.status_code == 500
    assert state.breaker.is_open("mock", "mock/strong")

    second = await client.post("/v1/chat/completions", json=_chat("mock/strong"))
    assert second.status_code == 503
    assert "circuit-open" in second.json()["error"]["message"]

    now[0] += 31.0
    third = await client.post("/v1/chat/completions", json=_chat("mock/strong"))
    assert third.status_code == 200
    assert state.breaker.is_open("mock", "mock/strong") is False


async def test_streaming_retries_before_first_chunk(
    client: AsyncClient,
    state: GatewayState,
) -> None:
    delays, sleeper = _capture_sleep()
    state.sleeper = sleeper
    state.config.router.max_retries = 1
    state.config.router.retry_backoff_seconds = 0.02
    state.registry.force_mock_error("server")

    async with client.stream(
        "POST", "/v1/chat/completions", json=_chat("mock/strong", stream=True)
    ) as response:
        assert response.status_code == 200
        text = "".join([line async for line in response.aiter_lines()])
    assert "[DONE]" in text
    assert delays == [0.02]


async def test_router_lab_compares_models_with_recorded_evidence(
    client: AsyncClient,
    state: GatewayState,
    config: AppConfig,
) -> None:
    task = "Explain one small retry helper."
    response = await client.post(
        "/v1/ops/studio/router/compare",
        json={
            "task": task,
            "models": ["mock/weak", "mock/strong"],
            "max_tokens": 16,
        },
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["measured"] is True
    assert body["is_estimate"] is False
    assert body["compared"] == 2
    assert body["task_sha256"] == hashlib.sha256(task.encode("utf-8")).hexdigest()
    assert len(body["results"]) == 2
    for result in body["results"]:
        assert result["status"] == "ok"
        assert result["measured"] is True
        assert result["provider"] == "mock"
        assert result["latency_ms"] >= 0.0
        assert result["prompt_tokens"] > 0
        assert "output_preview" not in result

    stored = Path(config.storage.router_lab).read_text(encoding="utf-8").splitlines()
    assert len(stored) == 1
    entry = json.loads(stored[0])
    assert task not in stored[0]
    assert entry["comparison_id"] == body["comparison_id"]
    assert entry["measured"] is True
    assert len(entry["results"]) == 2


async def test_router_lab_blocks_paid_models_in_free_only(
    client: AsyncClient,
    state: GatewayState,
    config: AppConfig,
) -> None:
    config.providers["paid"] = ProviderConfig(
        enabled=True,
        kind="openai",
        base_url="https://api.example.com/v1",
        api_key_env="PAID_KEY",
        free=False,
        feedback_possible=True,
    )
    state.registry.rebuild()
    state.catalog.upsert_many(
        [
            ModelInfo(
                id="paid/strong",
                provider="paid",
                context_window=32768,
                tools=True,
                free=False,
                price_in=0.001,
                price_out=0.002,
                quality=0.95,
            )
        ]
    )
    response = await client.post(
        "/v1/ops/studio/router/compare",
        json={"task": "Explain retries.", "models": ["paid/strong"]},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["compared"] == 0
    assert body["results"][0]["status"] == "blocked"
    assert body["results"][0]["reason"] == "free_only excludes paid model"
    assert body["results"][0]["measured"] is False


def test_paid_and_private_invariants_hold_under_randomized_requests(
    config: AppConfig,
) -> None:
    config.providers["remote"] = ProviderConfig(
        enabled=True,
        kind="openai",
        base_url="https://api.example.com/v1",
        api_key_env="REMOTE_KEY",
        free=False,
        feedback_possible=True,
    )
    config.privacy.allow_feedback_models = True
    state = GatewayState(config)
    mock = state.registry.get("mock")
    mock.models = [  # type: ignore[attr-defined]
        ModelInfo(
            id="mock/free",
            provider="mock",
            context_window=8192,
            tools=True,
            free=True,
            feedback_possible=False,
            quality=0.6,
        ),
        ModelInfo(
            id="mock/paid",
            provider="mock",
            context_window=32768,
            tools=True,
            free=False,
            feedback_possible=False,
            quality=0.9,
            price_in=0.001,
            price_out=0.002,
        ),
    ]
    state.catalog.upsert_many(
        [
            ModelInfo(
                id="remote/paid",
                provider="remote",
                context_window=32768,
                tools=True,
                free=False,
                feedback_possible=True,
                quality=0.95,
                price_in=0.001,
                price_out=0.002,
            )
        ]
    )
    rng = random.Random(20261218)
    for _ in range(60):
        free_only = rng.choice([True, False])
        require_consent = rng.choice([True, False])
        allow_paid = rng.choice([True, False])
        private = rng.choice([True, False])
        config.mode.free_only = free_only
        config.mode.require_paid_consent = require_consent
        request = ChatRequest(
            model="auto",
            messages=[ChatMessage(role="user", content="Fix retry tests")],
            ops={"allow_paid": allow_paid, "private": private},
        )
        kept, dropped = filter_candidates(
            request,
            state.registry,
            state.catalog,
            state.tracker,
            config,
            est_tokens=100,
        )
        assert kept or dropped
        kept_ids = {item.model for item in kept}
        if free_only:
            assert all(item.info is not None and item.info.free for item in kept)
        if not free_only and require_consent and not allow_paid:
            assert all(item.info is not None and item.info.free for item in kept)
        if private:
            assert "remote/paid" not in kept_ids
            assert all(
                not item.info.feedback_possible or item.provider in {"mock", "ollama"}
                for item in kept
                if item.info is not None
            )
