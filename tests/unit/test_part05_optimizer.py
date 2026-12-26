from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from httpx import ASGITransport, AsyncClient

from ops.config import AppConfig
from ops.gateway.app import create_app
from ops.gateway.state import GatewayState
from ops.optimizer.classifier import TaskCategory, TaskClassification, classify_task
from ops.optimizer.evaluator import BenchmarkSuite, EvalTaskType, EvaluationEngine
from ops.optimizer.matcher import match_model_to_task, match_models_to_task
from ops.optimizer.router import ModelRouter, RoutingContext, RoutingPolicy
from ops.optimizer.scorer import rank_models, score_model
from ops.providers.base import ModelInfo


def _classification(**overrides: object) -> TaskClassification:
    values: dict[str, object] = {
        "category": TaskCategory.GENERAL_CODING,
        "task_type": "code_edit",
        "confidence": 0.8,
        "complexity": 0.3,
        "context_requirement": "low",
        "reasoning_requirement": 0.2,
        "tool_requirement": 0.0,
        "structured_output_requirement": 0.0,
        "modality_requirement": "text",
        "estimated_input_tokens": 100,
        "estimated_output_tokens": 50,
        "latency_sensitivity": 0.4,
        "cost_sensitivity": 0.4,
        "reasons": ("test",),
        "alternatives": (),
    }
    values.update(overrides)
    return TaskClassification(**values)  # type: ignore[arg-type]


def _models() -> list[ModelInfo]:
    return [
        ModelInfo(
            id="mock/weak",
            provider="mock",
            context_window=2048,
            tools=False,
            free=True,
            quality=0.25,
            latency_ms=5.0,
        ),
        ModelInfo(
            id="mock/mid",
            provider="mock",
            context_window=8192,
            tools=True,
            free=True,
            quality=0.65,
            latency_ms=15.0,
        ),
        ModelInfo(
            id="mock/strong",
            provider="mock",
            context_window=32768,
            tools=True,
            free=True,
            quality=0.95,
            latency_ms=30.0,
        ),
    ]


def test_optimizer_classifier_returns_explainable_classification() -> None:
    result = classify_task("Add unit tests for the parser")
    assert isinstance(result, TaskClassification)
    assert result.category in set(TaskCategory)
    assert 0.0 <= result.confidence <= 1.0
    assert 0.0 <= result.complexity <= 1.0
    assert result.reasons
    payload = result.as_dict()
    assert payload["category"] == result.category.value
    assert payload["task_type"] == result.task_type
    assert payload["reasons"] == list(result.reasons)


def test_optimizer_matcher_handles_tools_context_and_modality() -> None:
    model = _models()[0]
    tool_match = match_model_to_task(model, _classification(tool_requirement=1.0))
    assert tool_match.eligible is False
    assert any("tool calling" in reason for reason in tool_match.exclusion_reasons)

    context_match = match_model_to_task(
        model,
        _classification(estimated_input_tokens=3000, estimated_output_tokens=100),
    )
    assert context_match.eligible is False
    assert context_match.context_fits is False
    assert any("Context window" in reason for reason in context_match.exclusion_reasons)

    multimodal = match_model_to_task(model, _classification(modality_requirement="multimodal"))
    assert multimodal.eligible is False
    assert any("multimodal" in reason for reason in multimodal.exclusion_reasons)

    eligible = match_model_to_task(_models()[1], _classification(tool_requirement=1.0))
    assert eligible.eligible is True
    assert eligible.context_fits is True


def test_optimizer_scorer_ranks_capable_model_first() -> None:
    models = _models()
    classification = _classification(category=TaskCategory.GENERAL_CODING, tool_requirement=1.0)
    matches = match_models_to_task(models, classification)
    models_by_id = {model.id: model for model in models}
    scores = rank_models(matches, models_by_id, classification)
    assert [score.model_id for score in scores][0] == "mock/strong"
    assert all(score.hard_requirements_met for score in scores if score.model_id != "mock/weak")
    assert scores[0].components.expected_quality > scores[1].components.expected_quality
    single = score_model(matches[0], models[0], classification)
    assert 0.0 <= single.total_score <= 1.0
    assert "components" in single.as_dict()


def test_optimizer_router_applies_policies_and_falls_back() -> None:
    router = ModelRouter(_models())
    auto = router.route(
        RoutingContext(
            task_description="Implement a parser for the config file",
            messages=[],
            tools=[{"function": {"name": "read_file"}}],
        )
    )
    assert auto.selected_model is not None
    assert auto.as_dict()["policy"] == "auto"
    assert auto.explanation
    assert auto.confidence >= 0.0

    fast = router.route(
        RoutingContext(
            task_description="Implement a parser for the config file",
            messages=[],
            policy=RoutingPolicy.LOW_LATENCY,
        )
    )
    assert fast.selected_model == "mock/weak"

    manual = router.route(
        RoutingContext(
            task_description="Add unit tests",
            messages=[],
            preferred_model="mock/mid",
            policy=RoutingPolicy.MANUAL,
        )
    )
    assert manual.selected_model == "mock/mid"

    missing = router.route(
        RoutingContext(
            task_description="Add unit tests",
            messages=[],
            preferred_model="mock/missing",
            policy=RoutingPolicy.MANUAL,
        )
    )
    assert missing.fallback_used is True
    assert missing.selected_model is not None

    blocked = ModelRouter(_models()[:1]).route(
        RoutingContext(
            task_description="Use tool calling to edit the file",
            messages=[],
            tools=[
                {"function": {"name": "edit"}},
                {"function": {"name": "read_file"}},
            ],
        )
    )
    assert blocked.selected_model is None
    assert blocked.fallback_used is True


def test_optimizer_evaluator_is_deterministic_and_requires_credentials_for_live() -> None:
    models = [
        {
            "id": "mock/strong",
            "provider": "mock",
            "quality": 0.95,
            "latency_ms": 30.0,
            "price_in": None,
        }
    ]
    engine = EvaluationEngine(models=models)
    cases = BenchmarkSuite.all_benchmarks()
    first = engine.evaluate(EvalTaskType.CODE_GENERATION, cases)
    second = engine.evaluate(EvalTaskType.CODE_GENERATION, cases)
    assert first.eval_id == second.eval_id
    assert first.summary["total_cases"] == len(cases)
    assert first.as_dict()["live"] is False
    try:
        engine.evaluate(EvalTaskType.CODE_GENERATION, cases, live=True)
    except ValueError as exc:
        assert "credentials" in str(exc)
    else:
        raise AssertionError("live evaluation without credentials must fail")


async def test_optimizer_endpoints_classify_match_score_and_route(
    state: GatewayState,
) -> None:
    app = create_app(state)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        classified = await client.post(
            "/v1/ops/optimizer/classify",
            json={"task_description": "Add unit tests for the parser"},
        )
        assert classified.status_code == 200
        assert classified.json()["category"]
        match = await client.post(
            "/v1/ops/optimizer/match",
            json={"task_description": "Add unit tests", "model_ids": ["mock/strong"]},
        )
        assert match.status_code == 200
        body = match.json()
        assert body["matches"] == ["mock/strong"]
        assert all(item["model_id"] == "mock/strong" for item in body["matches_detail"])

        scored = await client.post(
            "/v1/ops/optimizer/score",
            json={"task_description": "Add unit tests"},
        )
        assert scored.status_code == 200
        scores = scored.json()["scores"]
        assert scores
        assert scores[0]["model_id"] == "mock/strong"
        assert "components" in scores[0]

        routed = await client.post(
            "/v1/ops/optimizer/route",
            json={"task_description": "Add unit tests", "policy": "low_latency"},
        )
        assert routed.status_code == 200
        decision = routed.json()
        assert decision["policy"] == "low_latency"
        assert decision["selected_model"] == "mock/weak"
        assert decision["explanation"]

        invalid = await client.post(
            "/v1/ops/optimizer/route",
            json={"task_description": "Add unit tests", "policy": "nonexistent"},
        )
        assert invalid.status_code == 400
        assert invalid.json()["error"]["code"] == "invalid_policy"


async def test_optimizer_evaluate_and_decisions_endpoints(state: GatewayState) -> None:
    app = create_app(state)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        evaluated = await client.post(
            "/v1/ops/optimizer/evaluate",
            json={"task_type": "code_generation", "model_ids": ["mock/strong"]},
        )
        assert evaluated.status_code == 200
        body = evaluated.json()
        assert body["task_type"] == "code_generation"
        assert body["live"] is False
        assert body["summary"]["total_cases"] > 0

        invalid = await client.post("/v1/ops/optimizer/evaluate", json={"task_type": "unknown"})
        assert invalid.status_code == 400

        live_without_credentials = await client.post(
            "/v1/ops/optimizer/evaluate",
            json={"task_type": "code_generation", "live": True},
        )
        assert live_without_credentials.status_code == 400

        decisions = await client.get("/v1/ops/optimizer/decisions")
        assert decisions.status_code == 200
        assert decisions.json()["decisions"] == []


async def test_provider_health_and_model_preference_endpoints(
    config: AppConfig, state: GatewayState
) -> None:
    app = create_app(state)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        health = await client.get("/v1/ops/providers/mock/health")
        assert health.status_code == 200
        payload = health.json()
        assert payload["provider"] == "mock"
        assert payload["status"] == "configured"
        assert payload["live"] is False

        missing = await client.get("/v1/ops/providers/missing/health")
        assert missing.status_code == 404

        updated = await client.post(
            "/v1/ops/providers/mock/models/mock%2Fmid/preference?enabled=true"
        )
        assert updated.status_code == 200
        assert updated.json()["model"] == "mock/mid"
        assert updated.json()["enabled"] is True

        short = await client.post("/v1/ops/providers/mock/models/mid/preference?preferred=true")
        assert short.status_code == 200
        assert short.json()["preferred"] is True
        stored = state.catalog.preference("mock/mid")
        assert stored is not None
        assert stored["enabled"] is True
        assert stored["preferred"] is True

        invalid = await client.post("/v1/ops/providers/mock/models/mid/preference")
        assert invalid.status_code == 400

        assert config.auth.enabled is True


async def test_optimizer_route_execute_returns_mock_response_and_records_decision(
    state: GatewayState,
) -> None:
    app = create_app(state)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        routed = await client.post(
            "/v1/ops/optimizer/route",
            json={
                "task_description": "Add unit tests for the parser",
                "policy": "low_latency",
                "execute": True,
                "messages": [{"role": "user", "content": "Add unit tests for the parser"}],
                "session_id": "sess-exec",
            },
        )
        assert routed.status_code == 200, routed.text
        body = routed.json()
        assert body["selected_model"] == "mock/weak"
        assert body["policy"] == "low_latency"
        execution = body["execution"]
        assert execution["model"] == "mock/weak"
        assert execution["provider"] == "mock"
        assert execution["content"]
        assert execution["request_id"] == body["request_id"]
        assert execution["attempts"] >= 1

        decisions = await client.get(
            "/v1/ops/optimizer/decisions", params={"session_id": "sess-exec"}
        )
        assert decisions.status_code == 200
        entries = decisions.json()["decisions"]
        assert len(entries) == 1
        assert entries[0]["request_id"] == body["request_id"]
        assert entries[0]["selected"]["model"] == "mock/weak"
        assert entries[0]["execution"]["model"] == "mock/weak"


async def test_optimizer_route_execute_falls_back_when_provider_fails(
    state: GatewayState,
) -> None:
    provider = state.registry.get("mock")
    provider.fail_queue.append("rate_limit")
    app = create_app(state)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        routed = await client.post(
            "/v1/ops/optimizer/route",
            json={
                "task_description": "Add unit tests for the parser",
                "policy": "auto",
                "execute": True,
                "model_ids": ["mock/strong", "mock/mid"],
            },
        )
        assert routed.status_code == 200, routed.text
        body = routed.json()
        assert body["selected_model"] != "mock/strong"
        assert body["fallback_used"] is True
        execution = body["execution"]
        assert execution["model"] == body["selected_model"]
        assert any(item["kind"] == "rate_limit" for item in execution["failures"])
        assert any("mock/strong" in switch for switch in execution["switches"])


async def test_optimizer_evaluation_persists_lists_and_returns_results(
    state: GatewayState,
) -> None:
    app = create_app(state)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        first = await client.post(
            "/v1/ops/optimizer/evaluations",
            json={"task_type": "code_generation", "model_ids": ["mock/strong"]},
        )
        assert first.status_code == 200, first.text
        created = first.json()
        eval_id = created["eval_id"]
        assert created["status"] == "completed"
        assert created["benchmark_version"] == "benchmarks-v1"
        assert created["models"] == [{"model_id": "mock/strong", "provider": "mock"}]
        assert created["summary"]["total_cases"] == 2
        assert created["result_count"] == 2
        assert len(created["results"]) == 2

        second = await client.post(
            "/v1/ops/optimizer/evaluate",
            json={"task_type": "debugging", "model_ids": ["mock/mid"]},
        )
        assert second.status_code == 200, second.text
        second_id = second.json()["eval_id"]
        assert second_id != eval_id

        listed = await client.get("/v1/ops/optimizer/evaluations", params={"limit": 1})
        assert listed.status_code == 200
        page = listed.json()
        assert page["total"] == 2
        assert page["limit"] == 1
        assert page["has_more"] is True
        assert len(page["evaluations"]) == 1

        next_page = await client.get(
            "/v1/ops/optimizer/evaluations", params={"limit": 1, "offset": 1}
        )
        assert next_page.status_code == 200
        assert next_page.json()["total"] == 2
        assert next_page.json()["has_more"] is False
        assert len(next_page.json()["evaluations"]) == 1
        assert {
            page["evaluations"][0]["eval_id"],
            next_page.json()["evaluations"][0]["eval_id"],
        } == {
            eval_id,
            second_id,
        }

        filtered = await client.get(
            "/v1/ops/optimizer/evaluations",
            params={"task_type": "debugging", "status": "completed"},
        )
        assert filtered.status_code == 200
        filtered_body = filtered.json()
        assert filtered_body["total"] == 1
        assert filtered_body["evaluations"][0]["eval_id"] == second_id

        invalid = await client.get("/v1/ops/optimizer/evaluations", params={"status": "bogus"})
        assert invalid.status_code == 400
        assert invalid.json()["error"]["code"] == "invalid_request"

        detail = await client.get(f"/v1/ops/optimizer/evaluations/{eval_id}")
        assert detail.status_code == 200
        assert detail.json()["eval_id"] == eval_id
        assert detail.json()["result_count"] == 2

        results = await client.get(
            f"/v1/ops/optimizer/evaluations/{eval_id}/results", params={"limit": 1}
        )
        assert results.status_code == 200
        results_body = results.json()
        assert results_body["total"] == 2
        assert results_body["has_more"] is True
        assert len(results_body["results"]) == 1
        assert results_body["results"][0]["model_id"] == "mock/strong"

        remaining = await client.get(
            f"/v1/ops/optimizer/evaluations/{eval_id}/results",
            params={"limit": 1, "offset": 1},
        )
        assert remaining.status_code == 200
        assert remaining.json()["has_more"] is False
        assert len(remaining.json()["results"]) == 1
        assert {
            results_body["results"][0]["task_id"],
            remaining.json()["results"][0]["task_id"],
        } == {
            "coding_fizzbuzz",
            "coding_sort",
        }

        missing = await client.get("/v1/ops/optimizer/evaluations/missing")
        assert missing.status_code == 404
        missing_results = await client.get("/v1/ops/optimizer/evaluations/missing/results")
        assert missing_results.status_code == 404

        invalid_model = await client.post(
            "/v1/ops/optimizer/evaluations",
            json={"task_type": "code_generation", "model_ids": ["missing/model"]},
        )
        assert invalid_model.status_code == 400
        assert invalid_model.json()["error"]["code"] == "invalid_model"

        invalid_case = await client.post(
            "/v1/ops/optimizer/evaluations",
            json={
                "task_type": "code_generation",
                "model_ids": ["mock/strong"],
                "case_ids": ["nope"],
            },
        )
        assert invalid_case.status_code == 400


def test_evaluation_store_persists_failures_and_isolates_workspaces(tmp_path) -> None:
    from pathlib import Path

    from ops.optimizer.store import EvaluationStore

    store = EvaluationStore(Path(tmp_path) / "eval.db")
    created = store.create(
        eval_id="eval_a",
        task_type="debugging",
        benchmark_version="benchmarks-v1",
        models=[{"model_id": "mock/strong", "provider": "mock"}],
        workspace_id="ws_a",
        user_id="user_a",
        status="running",
    )
    assert created.status == "running"
    assert created.result_count == 0

    failed = store.fail("eval_a", "boom\nline2")
    assert failed is not None
    assert failed.status == "failed"
    assert failed.error == "boom line2"
    assert store.fail("missing", "ignored") is None

    store.create(
        eval_id="eval_b",
        task_type="code_generation",
        benchmark_version="benchmarks-v1",
        models=[{"model_id": "mock/mid", "provider": "mock"}],
        workspace_id="ws_b",
        user_id="user_b",
        status="running",
    )
    completed = store.complete(
        "eval_b",
        summary={"total_cases": 1},
        results=[
            {
                "task_id": "coding_fizzbuzz",
                "model_id": "mock/mid",
                "provider": "mock",
                "success": True,
                "correctness_score": 0.9,
                "tool_success": False,
                "latency_ms": 15.0,
                "cost_usd": None,
                "error_message": None,
                "output_hash": "abc",
            }
        ],
    )
    assert completed is not None
    assert completed.status == "completed"
    assert completed.result_count == 1
    assert completed.summary == {"total_cases": 1}

    assert store.get("eval_b", workspace_id="ws_a") is None
    rows, total = store.list(workspace_id="ws_a")
    assert total == 1
    assert [row.eval_id for row in rows] == ["eval_a"]
    rows_b, total_b = store.list(workspace_id="ws_b")
    assert total_b == 1
    assert rows_b[0].eval_id == "eval_b"
    rows_failed, total_failed = store.list(status="failed")
    assert total_failed == 1
    assert rows_failed[0].eval_id == "eval_a"
    assert store.results("eval_b", workspace_id="ws_a") is None
    page = store.results("eval_b", workspace_id="ws_b")
    assert page is not None
    items, result_total = page
    assert result_total == 1
    assert items[0]["task_id"] == "coding_fizzbuzz"


async def test_optimizer_evaluation_requires_session_csrf_and_developer_role(
    state: GatewayState,
) -> None:
    app = create_app(state)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as owner:
        signup = await owner.post(
            "/v1/ops/auth/signup",
            json={"email": "owner@example.com", "password": "correct horse battery staple"},
        )
        assert signup.status_code == 200, signup.text
        csrf = signup.json()["csrf"]
        workspace_id = signup.json()["user"]["workspace_id"]

        missing_csrf = await owner.post(
            "/v1/ops/optimizer/evaluate",
            json={"task_type": "debugging", "model_ids": ["mock/strong"]},
        )
        assert missing_csrf.status_code == 403
        assert missing_csrf.json()["error"]["code"] == "csrf_failed"

        created = await owner.post(
            "/v1/ops/optimizer/evaluate",
            headers={"x-ops-csrf": csrf},
            json={"task_type": "debugging", "model_ids": ["mock/strong"]},
        )
        assert created.status_code == 200, created.text
        assert created.json()["workspace_id"] == workspace_id
        assert created.json()["user_id"]
        eval_id = created.json()["eval_id"]

        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as anonymous:
            denied_list = await anonymous.get("/v1/ops/optimizer/evaluations")
            assert denied_list.status_code == 401
            assert denied_list.json()["error"]["code"] == "unauthorized"
            denied_create = await anonymous.post(
                "/v1/ops/optimizer/evaluate",
                json={"task_type": "debugging", "model_ids": ["mock/strong"]},
            )
            assert denied_create.status_code == 401

        state.auth.create_user(
            "viewer@example.com",
            "correct horse battery staple",
            role="viewer",
            workspace_id=workspace_id,
        )
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as viewer:
            login = await viewer.post(
                "/v1/ops/auth/login",
                json={
                    "email": "viewer@example.com",
                    "password": "correct horse battery staple",
                },
            )
            assert login.status_code == 200, login.text
            viewer_csrf = login.json()["csrf"]

            forbidden = await viewer.post(
                "/v1/ops/optimizer/evaluate",
                headers={"x-ops-csrf": viewer_csrf},
                json={"task_type": "debugging", "model_ids": ["mock/strong"]},
            )
            assert forbidden.status_code == 403
            assert forbidden.json()["error"]["code"] == "forbidden"

            visible = await viewer.get("/v1/ops/optimizer/evaluations")
            assert visible.status_code == 200
            assert visible.json()["total"] == 1
            assert visible.json()["evaluations"][0]["eval_id"] == eval_id
            detail = await viewer.get(f"/v1/ops/optimizer/evaluations/{eval_id}")
            assert detail.status_code == 200
            results = await viewer.get(f"/v1/ops/optimizer/evaluations/{eval_id}/results")
            assert results.status_code == 200
            assert results.json()["total"] == 1


def test_evaluation_store_reloads_replaces_results_and_handles_concurrency(tmp_path: Path) -> None:
    from ops.optimizer.store import EvaluationStore

    database = tmp_path / "evaluations.db"
    store = EvaluationStore(database)

    def result(task_id: str) -> dict[str, object]:
        return {
            "task_id": task_id,
            "model_id": "mock/strong",
            "provider": "mock",
            "success": True,
            "correctness_score": 1.0,
            "tool_success": False,
            "latency_ms": 12.0,
            "cost_usd": None,
            "error_message": None,
            "output_hash": "digest",
        }

    store.create(
        eval_id="eval_replace",
        task_type="debugging",
        benchmark_version="benchmarks-v1",
        models=[{"model_id": "mock/strong", "provider": "mock"}],
        workspace_id="ws_replace",
        user_id="user_replace",
    )
    store.complete(
        "eval_replace",
        summary={"total_cases": 2},
        results=[result("debug_one"), result("debug_two")],
    )
    replaced = store.complete(
        "eval_replace",
        summary={"total_cases": 1},
        results=[result("debug_replacement")],
    )
    assert replaced is not None
    assert replaced.result_count == 1

    reloaded = EvaluationStore(database)
    record = reloaded.get("eval_replace", workspace_id="ws_replace")
    assert record is not None
    assert record.status == "completed"
    assert record.summary == {"total_cases": 1}
    assert record.result_count == 1
    assert reloaded.get("eval_replace", workspace_id="ws_other") is None
    page = reloaded.results("eval_replace", workspace_id="ws_replace")
    assert page is not None
    items, total = page
    assert total == 1
    assert items[0]["task_id"] == "debug_replacement"

    def persist(index: int) -> str:
        eval_id = f"eval_concurrent_{index}"
        store.create(
            eval_id=eval_id,
            task_type="code_generation",
            benchmark_version="benchmarks-v1",
            models=[{"model_id": "mock/mid", "provider": "mock"}],
            workspace_id="ws_concurrent",
            user_id="user_concurrent",
        )
        store.complete(
            eval_id,
            summary={"total_cases": 1},
            results=[result(f"task_{index}")],
        )
        return eval_id

    with ThreadPoolExecutor(max_workers=4) as pool:
        created = list(pool.map(persist, range(8)))
    assert len(set(created)) == 8

    rows, total_rows = reloaded.list(workspace_id="ws_concurrent", limit=20)
    assert total_rows == 8
    assert {row.eval_id for row in rows} == set(created)
    assert all(row.result_count == 1 for row in rows)


async def test_optimizer_evaluation_persists_failed_run(state: GatewayState, monkeypatch) -> None:
    from ops.optimizer.evaluator import EvaluationEngine

    def explode(*_args: object, **_kwargs: object) -> None:
        raise RuntimeError("synthetic evaluator failure")

    monkeypatch.setattr(EvaluationEngine, "evaluate", explode)
    app = create_app(state)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        failed = await client.post(
            "/v1/ops/optimizer/evaluate",
            json={"task_type": "debugging", "model_ids": ["mock/strong"]},
        )
        assert failed.status_code == 500
        assert failed.json()["error"]["code"] == "evaluation_failed"

        listed = await client.get("/v1/ops/optimizer/evaluations", params={"status": "failed"})
        assert listed.status_code == 200
        body = listed.json()
        assert body["total"] == 1
        record = body["evaluations"][0]
        assert record["status"] == "failed"
        assert record["result_count"] == 0
        assert "synthetic evaluator failure" in record["error"]

        results = await client.get(f"/v1/ops/optimizer/evaluations/{record['eval_id']}/results")
        assert results.status_code == 200
        assert results.json()["total"] == 0


async def test_optimizer_evaluations_are_workspace_scoped_across_accounts(
    state: GatewayState,
) -> None:
    password = "correct horse battery staple"
    app = create_app(state)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        owner = await client.post(
            "/v1/ops/auth/signup",
            json={"email": "eval-owner@example.com", "password": password},
        )
        assert owner.status_code == 200, owner.text
        owner_csrf = owner.json()["csrf"]
        owner_workspace = owner.json()["user"]["workspace_id"]
        created = await client.post(
            "/v1/ops/optimizer/evaluate",
            headers={"x-ops-csrf": owner_csrf},
            json={"task_type": "code_generation", "model_ids": ["mock/strong"]},
        )
        assert created.status_code == 200, created.text
        eval_id = created.json()["eval_id"]
        assert created.json()["workspace_id"] == owner_workspace

        await client.post("/v1/ops/auth/logout", headers={"x-ops-csrf": owner_csrf})
        other_workspace = state.auth.create_workspace("Other evaluation workspace")
        state.auth.create_user(
            "eval-other@example.com", password, role="owner", workspace_id=other_workspace
        )
        login = await client.post(
            "/v1/ops/auth/login",
            json={"email": "eval-other@example.com", "password": password},
        )
        assert login.status_code == 200, login.text

        listed = await client.get("/v1/ops/optimizer/evaluations")
        assert listed.status_code == 200
        assert listed.json()["total"] == 0
        detail = await client.get(f"/v1/ops/optimizer/evaluations/{eval_id}")
        assert detail.status_code == 404
        results = await client.get(f"/v1/ops/optimizer/evaluations/{eval_id}/results")
        assert results.status_code == 404

    records, total = state.evaluation_store.list(limit=10)
    assert total == 1
    assert records[0].eval_id == eval_id
    assert records[0].workspace_id == owner_workspace


async def test_optimizer_route_manual_preferred_fallback_is_explicit(
    state: GatewayState,
) -> None:
    app = create_app(state)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        missing = await client.post(
            "/v1/ops/optimizer/route",
            json={
                "task_description": "Add unit tests for the parser",
                "policy": "manual",
                "preferred_model": "mock/missing",
            },
        )
        assert missing.status_code == 200, missing.text
        missing_body = missing.json()
        assert missing_body["selected_model"] is not None
        assert missing_body["fallback_used"] is True
        assert "Requested model 'mock/missing' not found" in missing_body["fallback_reason"]
        assert "Fallback:" in missing_body["explanation"]

        ineligible = await client.post(
            "/v1/ops/optimizer/route",
            json={
                "task_description": "Use tool calling to edit the file",
                "tools": [
                    {"function": {"name": "read_file"}},
                    {"function": {"name": "edit"}},
                ],
                "model_ids": ["mock/weak", "mock/mid"],
                "policy": "manual",
                "preferred_model": "mock/weak",
            },
        )
        assert ineligible.status_code == 200, ineligible.text
        ineligible_body = ineligible.json()
        assert ineligible_body["selected_model"] == "mock/mid"
        assert ineligible_body["fallback_used"] is True
        assert "Requested model 'mock/weak' is not eligible" in ineligible_body["fallback_reason"]


async def test_optimizer_route_manual_failure_does_not_silently_switch(
    state: GatewayState,
) -> None:
    provider = state.registry.get("mock")
    provider.fail_queue.append("rate_limit")
    app = create_app(state)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        failed = await client.post(
            "/v1/ops/optimizer/route",
            headers={"x-request-id": "req-manual-fail"},
            json={
                "task_description": "Add unit tests for the parser",
                "policy": "manual",
                "preferred_model": "mock/strong",
                "model_ids": ["mock/strong", "mock/mid"],
                "execute": True,
            },
        )
        assert failed.status_code == 429
        assert provider.failures == ["rate_limit"]

        decisions = await client.get(
            "/v1/ops/optimizer/decisions", params={"request_id": "req-manual-fail"}
        )
        assert decisions.status_code == 200
        entries = decisions.json()["decisions"]
        assert len(entries) == 1
        assert entries[0]["selected"] is None
        assert entries[0]["switches"] == []
        assert entries[0]["attempts"] == 1
        assert entries[0]["retries"] == 0
        assert "mock/strong failed (rate_limit)" in entries[0]["reason"]


async def test_optimizer_route_respects_allow_fallback_false(state: GatewayState) -> None:
    provider = state.registry.get("mock")
    provider.fail_queue.append("rate_limit")
    app = create_app(state)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        failed = await client.post(
            "/v1/ops/optimizer/route",
            headers={"x-request-id": "req-no-fallback"},
            json={
                "task_description": "Add unit tests for the parser",
                "policy": "auto",
                "model_ids": ["mock/strong", "mock/mid"],
                "allow_fallback": False,
                "execute": True,
            },
        )
        assert failed.status_code == 429
        assert provider.failures == ["rate_limit"]

        decisions = await client.get(
            "/v1/ops/optimizer/decisions", params={"request_id": "req-no-fallback"}
        )
        entries = decisions.json()["decisions"]
        assert len(entries) == 1
        assert entries[0]["selected"] is None
        assert entries[0]["switches"] == []


async def test_optimizer_route_caps_fallback_attempts(state: GatewayState) -> None:
    provider = state.registry.get("mock")
    provider.fail_queue.extend(["rate_limit", "rate_limit", "rate_limit"])
    app = create_app(state)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        failed = await client.post(
            "/v1/ops/optimizer/route",
            headers={"x-request-id": "req-fallback-cap"},
            json={
                "task_description": "Add unit tests for the parser",
                "policy": "auto",
                "model_ids": ["mock/strong", "mock/mid", "mock/weak"],
                "max_fallback_attempts": 1,
                "execute": True,
            },
        )
        assert failed.status_code == 429
        assert provider.failures == ["rate_limit", "rate_limit"]

        decisions = await client.get(
            "/v1/ops/optimizer/decisions", params={"request_id": "req-fallback-cap"}
        )
        entries = decisions.json()["decisions"]
        assert len(entries) == 1
        assert entries[0]["selected"] is None
        assert entries[0]["switches"] == ["mock/strong:rate_limit"]
        assert "mock/mid failed (rate_limit)" in entries[0]["reason"]
        assert "mock/weak" not in entries[0]["reason"]
        assert entries[0]["attempts"] == 2
        assert entries[0]["retries"] == 0


async def test_optimizer_route_retries_and_exhaustion_are_bounded(
    state: GatewayState,
) -> None:
    async def no_sleep(_delay: float) -> None:
        return None

    state.sleeper = no_sleep
    state.config.router.max_retries = 2
    provider = state.registry.get("mock")
    app = create_app(state)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        provider.fail_queue.extend(["server", "server"])
        recovered = await client.post(
            "/v1/ops/optimizer/route",
            json={
                "task_description": "Add unit tests for the parser",
                "policy": "auto",
                "model_ids": ["mock/strong"],
                "execute": True,
            },
        )
        assert recovered.status_code == 200, recovered.text
        execution = recovered.json()["execution"]
        assert execution["model"] == "mock/strong"
        assert execution["attempts"] == 3
        assert execution["retries"] == 2
        assert provider.failures == ["server", "server"]

        provider.failures.clear()
        state.registry.get("mock").fail_queue.extend(["server", "server", "server"])
        state.config.router.max_retries = 1
        exhausted = await client.post(
            "/v1/ops/optimizer/route",
            headers={"x-request-id": "req-retry-exhausted"},
            json={
                "task_description": "Add unit tests for the parser",
                "policy": "auto",
                "model_ids": ["mock/strong"],
                "execute": True,
            },
        )
        assert exhausted.status_code == 500
        assert provider.failures == ["server", "server"]

        decisions = await client.get(
            "/v1/ops/optimizer/decisions",
            params={"request_id": "req-retry-exhausted"},
        )
        entries = decisions.json()["decisions"]
        assert len(entries) == 1
        assert entries[0]["selected"] is None
        assert entries[0]["switches"] == []
        assert entries[0]["attempts"] == 2
        assert entries[0]["retries"] == 1
