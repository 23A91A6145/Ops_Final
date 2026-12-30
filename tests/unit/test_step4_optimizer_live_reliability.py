from __future__ import annotations

import hashlib
from pathlib import Path
from types import SimpleNamespace

import pytest
from httpx import ASGITransport, AsyncClient

from ops.config import ProviderConfig
from ops.gateway.app import create_app
from ops.gateway.state import GatewayState
from ops.optimizer.evaluator import (
    BENCHMARK_VERSION,
    EvalCase,
    EvalTaskType,
    EvaluationEngine,
    LiveCompletion,
    ProviderEvaluationTransport,
)
from ops.optimizer.matcher import match_model_to_task
from ops.optimizer.scorer import (
    DEFAULT_RELIABILITY,
    compute_reliability_scores,
    reliability_from_outcomes,
    score_model,
)
from ops.optimizer.store import EvaluationStore
from ops.providers.base import ModelInfo


class FakeTransport:
    def __init__(self) -> None:
        self.calls: list[tuple[str, str, str | None]] = []

    def complete(self, model, case, credential):
        self.calls.append((str(model["id"]), case.task_id, credential))
        if case.task_id == "ok":
            return LiveCompletion(
                output="FizzBuzz program output",
                latency_ms=12.5,
                cost_usd=0.0015,
                tool_success=True,
                usage={"prompt_tokens": 20, "completion_tokens": 10},
            )
        if case.task_id == "error":
            raise RuntimeError(f"provider rejected key {credential}")
        return LiveCompletion(output="totally unrelated", latency_ms=4.0)


def test_live_evaluation_uses_injected_transport_and_normalizes_results() -> None:
    cases = [
        EvalCase(
            task_id="ok",
            task_type=EvalTaskType.CODE_GENERATION,
            prompt="print FizzBuzz",
            expected_output="FizzBuzz",
        ),
        EvalCase(
            task_id="bad",
            task_type=EvalTaskType.CODE_GENERATION,
            prompt="print FizzBuzz",
            expected_output="FizzBuzz",
        ),
        EvalCase(
            task_id="error",
            task_type=EvalTaskType.CODE_GENERATION,
            prompt="print FizzBuzz",
            expected_output="FizzBuzz",
        ),
    ]
    transport = FakeTransport()
    engine = EvaluationEngine(
        models=[{"id": "fake/model", "provider": "fake", "quality": 0.5}],
        live_transport=transport,
    )
    result = engine.evaluate(
        EvalTaskType.CODE_GENERATION,
        cases,
        live=True,
        credentials={"fake": "secret-key-123"},
        eval_id="eval-live-test",
    )

    assert result.live is True
    assert result.eval_id == "eval-live-test"
    assert transport.calls == [
        ("fake/model", "ok", "secret-key-123"),
        ("fake/model", "bad", "secret-key-123"),
        ("fake/model", "error", "secret-key-123"),
    ]
    ok, bad, errored = result.results
    assert ok.success is True
    assert ok.correctness_score == 1.0
    assert ok.tool_success is True
    assert ok.latency_ms == 12.5
    assert ok.cost_usd == 0.0015
    assert ok.output_hash == hashlib.sha256(b"FizzBuzz program output").hexdigest()
    assert ok.error_message is None

    assert bad.success is False
    assert bad.correctness_score < 0.5
    assert bad.error_message == "live output did not match expected output"
    assert bad.output_hash == hashlib.sha256(b"totally unrelated").hexdigest()

    assert errored.success is False
    assert errored.error_message is not None
    assert "secret-key-123" not in errored.error_message
    assert "***" in errored.error_message
    assert result.summary["total_cases"] == 3


def test_provider_adapter_transport_is_pluggable_without_network(monkeypatch) -> None:
    from ops.optimizer import evaluator as evaluator_module

    class FakeProvider:
        def __init__(self) -> None:
            self.requests = []

        async def chat(self, request, model):
            self.requests.append((request, model))
            return SimpleNamespace(
                choices=[SimpleNamespace(message={"content": "FizzBuzz"})],
                usage=SimpleNamespace(prompt_tokens=100, completion_tokens=20, total_tokens=120),
            )

    provider = FakeProvider()
    monkeypatch.setattr(evaluator_module, "_build_provider", lambda *_args: provider)
    engine = EvaluationEngine(
        models=[
            {
                "id": "fake/model",
                "provider": "fake",
                "quality": 0.5,
                "price_in": 0.01,
                "price_out": 0.02,
            }
        ],
        provider_configs={"fake": object()},
    )
    case = EvalCase(
        task_id="ok",
        task_type=EvalTaskType.CODE_GENERATION,
        prompt="print FizzBuzz",
        expected_output="FizzBuzz",
        max_tokens=64,
    )
    result = engine.evaluate(
        EvalTaskType.CODE_GENERATION,
        [case],
        live=True,
        credentials={"fake": "configured-key"},
    )
    live_result = result.results[0]
    assert live_result.success is True
    assert live_result.correctness_score == 1.0
    assert live_result.cost_usd == pytest.approx(0.0014)
    assert live_result.latency_ms is not None and live_result.latency_ms >= 0
    assert provider.requests
    assert provider.requests[0][0].messages[0].content == "print FizzBuzz"
    assert provider.requests[0][1] == "fake/model"
    assert isinstance(ProviderEvaluationTransport({"fake": object()}), ProviderEvaluationTransport)


def test_live_evaluation_requires_credentials_before_calling_transport() -> None:
    called = False

    def transport(_model, _case, _credential):
        nonlocal called
        called = True
        return LiveCompletion(output="never")

    engine = EvaluationEngine(
        models=[{"id": "fake/model", "provider": "fake"}],
        live_transport=transport,
    )
    with pytest.raises(ValueError, match="credentials"):
        engine.evaluate(
            EvalTaskType.CODE_GENERATION,
            [
                EvalCase(
                    task_id="ok",
                    task_type=EvalTaskType.CODE_GENERATION,
                    prompt="p",
                )
            ],
            live=True,
        )
    assert called is False


async def test_live_evaluation_endpoint_persists_when_credentials_configured(
    state: GatewayState, monkeypatch
) -> None:
    from ops.optimizer import evaluator as evaluator_module

    state.config.providers["fake"] = ProviderConfig(
        enabled=True,
        kind="openai",
        base_url="http://127.0.0.1:9/v1",
        api_key_env="FAKE_PROVIDER_KEY",
        models=["model"],
    )
    fake_model = ModelInfo(id="fake/model", provider="fake", quality=0.9, latency_ms=10.0)
    monkeypatch.setattr(state.registry, "models", lambda: [fake_model])
    configured: dict[str, str] = {}
    monkeypatch.setattr(
        state.secrets,
        "get",
        lambda provider, env_var=None: configured.get(provider),
    )

    class FakeProvider:
        async def chat(self, request, model):
            return SimpleNamespace(
                choices=[SimpleNamespace(message={"content": "FizzBuzz"})],
                usage=SimpleNamespace(prompt_tokens=12, completion_tokens=4, total_tokens=16),
            )

    monkeypatch.setattr(evaluator_module, "_build_provider", lambda *_args: FakeProvider())
    app = create_app(state)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        missing_credentials = await client.post(
            "/v1/ops/optimizer/evaluate",
            json={"task_type": "code_generation", "model_ids": ["fake/model"], "live": True},
        )
        assert missing_credentials.status_code == 400
        assert missing_credentials.json()["error"]["code"] == "live_credentials_required"
        configured["fake"] = "fake-configured-key"

        evaluated = await client.post(
            "/v1/ops/optimizer/evaluate",
            json={
                "task_type": "code_generation",
                "model_ids": ["fake/model"],
                "live": True,
                "case_ids": ["coding_fizzbuzz"],
            },
        )
        assert evaluated.status_code == 200, evaluated.text
        body = evaluated.json()
        assert body["live"] is True
        assert body["status"] == "completed"
        assert body["result_count"] == 1
        assert body["results"][0]["model_id"] == "fake/model"
        assert body["results"][0]["success"] is True
        stored = state.evaluation_store.get(body["eval_id"])
        assert stored is not None
        assert stored.live is True


def test_reliability_scores_use_persisted_outcomes(tmp_path: Path) -> None:
    store = EvaluationStore(tmp_path / "evaluations.db")
    store.create(
        eval_id="eval-ws1",
        task_type="code_generation",
        benchmark_version=BENCHMARK_VERSION,
        models=[
            {"model_id": "mock/strong", "provider": "mock"},
            {"model_id": "mock/weak", "provider": "mock"},
            {"model_id": "mock/mixed", "provider": "mock"},
        ],
        workspace_id="ws-1",
        status="running",
    )
    results: list[dict[str, object]] = []
    for _ in range(4):
        results.append(
            {
                "task_id": "t",
                "model_id": "mock/strong",
                "provider": "mock",
                "success": True,
                "correctness_score": 1.0,
                "tool_success": True,
                "latency_ms": 10.0,
            }
        )
        results.append(
            {
                "task_id": "t",
                "model_id": "mock/weak",
                "provider": "mock",
                "success": False,
                "correctness_score": 0.0,
                "tool_success": False,
                "latency_ms": 10.0,
            }
        )
    for i in range(4):
        results.append(
            {
                "task_id": "t",
                "model_id": "mock/mixed",
                "provider": "mock",
                "success": i < 2,
                "correctness_score": 0.5,
                "tool_success": i < 2,
                "latency_ms": 10.0,
            }
        )
    store.complete("eval-ws1", summary={}, results=results)
    store.create(
        eval_id="eval-ws2",
        task_type="code_generation",
        benchmark_version=BENCHMARK_VERSION,
        models=[{"model_id": "other/model", "provider": "other"}],
        workspace_id="ws-2",
        status="running",
    )
    store.complete(
        "eval-ws2",
        summary={},
        results=[
            {
                "task_id": "t",
                "model_id": "other/model",
                "provider": "other",
                "success": True,
                "correctness_score": 1.0,
                "tool_success": True,
                "latency_ms": 5.0,
            }
        ],
    )

    outcomes = store.model_outcomes(workspace_id="ws-1")
    assert {item["model_id"]: item["attempts"] for item in outcomes} == {
        "mock/mixed": 4,
        "mock/strong": 4,
        "mock/weak": 4,
    }
    scores = compute_reliability_scores(store, workspace_id="ws-1")
    assert scores["mock/strong"] == pytest.approx(0.9)
    assert scores["mock/weak"] == pytest.approx(0.4)
    assert scores["mock/mixed"] == pytest.approx(0.65)
    assert "other/model" not in scores
    assert compute_reliability_scores(store, workspace_id="ws-missing") == {}
    assert reliability_from_outcomes([]) == {}

    model = ModelInfo(
        id="mock/strong",
        provider="mock",
        context_window=8192,
        tools=True,
        quality=0.9,
        latency_ms=20.0,
    )
    from ops.optimizer.classifier import TaskCategory, TaskClassification

    task = TaskClassification(
        category=TaskCategory.GENERAL_CODING,
        task_type="code_edit",
        confidence=0.8,
        complexity=0.3,
        context_requirement="low",
        reasoning_requirement=0.2,
        tool_requirement=0.0,
        structured_output_requirement=0.0,
        modality_requirement="text",
        estimated_input_tokens=100,
        estimated_output_tokens=50,
        latency_sensitivity=0.4,
        cost_sensitivity=0.4,
        reasons=("test",),
        alternatives=(),
    )
    match = match_model_to_task(model, task)
    default_score = score_model(match, model, task)
    low_score = score_model(match, model, task, reliability_score=scores["mock/weak"])
    high_score = score_model(match, model, task, reliability_score=scores["mock/strong"])
    assert default_score.components.reliability == DEFAULT_RELIABILITY
    assert low_score.components.reliability == pytest.approx(0.4)
    assert high_score.components.reliability == pytest.approx(0.9)
    assert high_score.total_score > low_score.total_score


async def test_optimizer_score_endpoint_uses_persisted_reliability(
    state: GatewayState,
) -> None:
    state.evaluation_store.create(
        eval_id="eval-score",
        task_type="code_editing",
        benchmark_version=BENCHMARK_VERSION,
        models=[{"model_id": "mock/strong", "provider": "mock"}],
        status="running",
    )
    state.evaluation_store.complete(
        "eval-score",
        summary={},
        results=[
            {
                "task_id": "t",
                "model_id": "mock/strong",
                "provider": "mock",
                "success": False,
                "correctness_score": 0.0,
                "tool_success": False,
                "latency_ms": 5.0,
            }
        ],
    )
    app = create_app(state)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post(
            "/v1/ops/optimizer/score",
            json={"task_description": "Add unit tests for the parser"},
        )
        assert response.status_code == 200, response.text
        scores = {item["model_id"]: item for item in response.json()["scores"]}
        assert scores["mock/strong"]["components"]["reliability"] == pytest.approx(0.64)
        assert scores["mock/mid"]["components"]["reliability"] == DEFAULT_RELIABILITY
