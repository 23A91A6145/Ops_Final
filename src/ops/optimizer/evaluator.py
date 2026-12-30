"""Evaluation Engine - Phase 5.

Provides reproducible, deterministic evaluation of model performance on
coding-related tasks. Live evaluations require explicit user-provided
credentials and are disabled by default.
"""

from __future__ import annotations

import asyncio
import hashlib
import re
import time
from collections.abc import Callable, Mapping
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum
from typing import Any, Protocol

from ops.secrets.store import SecretStore

BENCHMARK_VERSION = "benchmarks-v1"


class LiveTransportError(RuntimeError):
    """Raised when a live evaluation transport cannot complete a request."""


@dataclass(frozen=True)
class LiveCompletion:
    """Normalized output from a live evaluation transport."""

    output: str
    latency_ms: float | None = None
    cost_usd: float | None = None
    tool_success: bool | None = None
    error: str | None = None
    usage: dict[str, Any] = field(default_factory=dict)


class LiveEvaluationTransport(Protocol):
    """Pluggable live model transport used only when live=True."""

    def complete(
        self,
        model: Mapping[str, Any],
        case: EvalCase,
        credential: str | None,
    ) -> LiveCompletion | Mapping[str, Any] | str: ...


LiveTransport = (
    LiveEvaluationTransport
    | Callable[
        [Mapping[str, Any], "EvalCase", str | None], LiveCompletion | Mapping[str, Any] | str
    ]
)


class _StaticSecrets(SecretStore):
    """Secret lookup adapter that exposes one resolved credential to an adapter."""

    def __init__(self, credential: str | None) -> None:
        self.credential = credential

    def get(self, provider: str, env_var: str | None = None) -> str | None:
        return self.credential


def _estimate_cost(
    model: Mapping[str, Any], prompt_tokens: int, completion_tokens: int
) -> float | None:
    if prompt_tokens <= 0 and completion_tokens <= 0:
        return None
    price_in = model.get("price_in")
    price_out = model.get("price_out")
    if price_in is None and price_out is None:
        return None
    in_cost = (max(0, prompt_tokens) / 1000.0) * float(price_in or 0.0)
    out_cost = (max(0, completion_tokens) / 1000.0) * float(price_out or 0.0)
    return round(in_cost + out_cost, 6)


def _extract_content(message: Mapping[str, Any]) -> str:
    content = message.get("content")
    if isinstance(content, list):
        parts: list[str] = []
        for part in content:
            if isinstance(part, Mapping):
                text = part.get("text")
                if text is not None:
                    parts.append(str(text))
            elif part is not None:
                parts.append(str(part))
        return "".join(parts)
    if content is None:
        return ""
    return str(content)


def _extract_tool_names(message: Mapping[str, Any]) -> set[str]:
    names: set[str] = set()
    raw_calls = message.get("tool_calls")
    if not isinstance(raw_calls, list):
        return names
    for item in raw_calls:
        if not isinstance(item, Mapping):
            continue
        function = item.get("function")
        if isinstance(function, Mapping) and function.get("name"):
            names.add(str(function["name"]))
        elif item.get("name"):
            names.add(str(item["name"]))
    return names


class ProviderEvaluationTransport:
    """Live transport backed by the existing provider adapter classes."""

    def __init__(self, provider_configs: Mapping[str, Any] | None = None) -> None:
        self.provider_configs = dict(provider_configs or {})

    def complete(
        self,
        model: Mapping[str, Any],
        case: EvalCase,
        credential: str | None,
    ) -> LiveCompletion:
        provider_id = str(model.get("provider") or "").strip()
        config = self.provider_configs.get(provider_id)
        if config is None:
            raise LiveTransportError(f"no provider configuration for {provider_id or 'unknown'}")
        result = _run_sync(self._complete_async(provider_id, config, model, case, credential))
        return result if isinstance(result, LiveCompletion) else _coerce_completion(result)

    async def _complete_async(
        self,
        provider_id: str,
        config: Any,
        model: Mapping[str, Any],
        case: EvalCase,
        credential: str | None,
    ) -> LiveCompletion:
        from ops.providers.base import ChatMessage, ChatRequest

        provider = _build_provider(provider_id, config, credential)
        try:
            request = ChatRequest(
                model=str(model.get("id") or model.get("model_id") or provider_id),
                messages=[ChatMessage(role="user", content=case.prompt)],
                max_tokens=case.max_tokens,
                temperature=0.0,
            )
            started = time.perf_counter()
            try:
                response = await provider.chat(request, request.model)
            except Exception as exc:
                raise LiveTransportError(_safe_error(exc, credential)) from exc
            elapsed_ms = (time.perf_counter() - started) * 1000.0
            choices = list(getattr(response, "choices", []) or [])
            if not choices:
                raise LiveTransportError("provider returned no choices")
            message = choices[0].message or {}
            output = _extract_content(message)
            tool_names = _extract_tool_names(message)
            expected_tools = list(case.expected_tool_calls)
            tool_success = all(name in tool_names for name in expected_tools)
            usage = getattr(response, "usage", None)
            prompt_tokens = int(getattr(usage, "prompt_tokens", 0) or 0)
            completion_tokens = int(getattr(usage, "completion_tokens", 0) or 0)
            cost_usd = _estimate_cost(model, prompt_tokens, completion_tokens)
            return LiveCompletion(
                output=output,
                latency_ms=round(elapsed_ms, 2),
                cost_usd=cost_usd,
                tool_success=tool_success,
                usage={
                    "prompt_tokens": prompt_tokens,
                    "completion_tokens": completion_tokens,
                    "total_tokens": int(getattr(usage, "total_tokens", 0) or 0),
                },
            )
        finally:
            aclose = getattr(provider, "aclose", None)
            if callable(aclose):
                await aclose()


def _build_provider(provider_id: str, config: Any, credential: str | None) -> Any:
    from ops.providers.anthropic import AnthropicProvider
    from ops.providers.gemini import GeminiProvider
    from ops.providers.groq import GroqProvider
    from ops.providers.mock import MockProvider
    from ops.providers.ollama import OllamaProvider
    from ops.providers.openai_compatible import OpenAICompatibleProvider
    from ops.providers.openrouter import OpenRouterProvider

    secrets = _StaticSecrets(credential)
    kind = str(getattr(config, "kind", "openai") or "openai")
    if kind == "mock":
        return MockProvider(provider_id=provider_id)
    if kind == "anthropic":
        return AnthropicProvider(provider_id, config, secrets)
    if kind == "gemini":
        return GeminiProvider(provider_id, config, secrets)
    if kind == "openrouter":
        return OpenRouterProvider(provider_id, config, secrets)
    if kind == "groq":
        return GroqProvider(provider_id, config, secrets)
    if kind == "ollama":
        return OllamaProvider(provider_id, config, secrets)
    return OpenAICompatibleProvider(provider_id, config, secrets)


def _run_sync(coroutine: Any) -> Any:
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(coroutine)
    with ThreadPoolExecutor(max_workers=1) as pool:
        return pool.submit(asyncio.run, coroutine).result()


def _safe_error(exc: BaseException, credential: str | None) -> str:
    message = str(exc).replace(chr(13), " ").replace(chr(10), " ").strip()
    if credential:
        message = message.replace(credential, "***")
    return message[:300] or type(exc).__name__


def _resolve_credential(provider: str, credentials: Mapping[str, str] | None) -> str | None:
    if not credentials:
        return None
    keys = (
        provider,
        provider.upper(),
        f"{provider}_api_key",
        f"{provider.upper()}_API_KEY",
        "api_key",
        "default",
    )
    for key in keys:
        value = credentials.get(key)
        if value and str(value).strip():
            return str(value).strip()
    if len(credentials) == 1:
        value = next(iter(credentials.values()))
        if value and str(value).strip():
            return str(value).strip()
    return None


def _coerce_completion(
    raw: LiveCompletion | Mapping[str, Any] | str,
) -> LiveCompletion:
    if isinstance(raw, LiveCompletion):
        return raw
    if isinstance(raw, str):
        return LiveCompletion(output=raw)
    if isinstance(raw, Mapping):
        output = raw.get("output", raw.get("content", raw.get("text", "")))
        error = raw.get("error")
        latency = raw.get("latency_ms")
        cost = raw.get("cost_usd")
        tool_success = raw.get("tool_success")
        usage = raw.get("usage")
        return LiveCompletion(
            output="" if output is None else str(output),
            latency_ms=float(latency) if latency is not None else None,
            cost_usd=float(cost) if cost is not None else None,
            tool_success=bool(tool_success) if tool_success is not None else None,
            error=str(error) if error else None,
            usage=dict(usage) if isinstance(usage, Mapping) else {},
        )
    raise LiveTransportError(f"unsupported live transport result: {type(raw).__name__}")


def _score_live_output(
    case: EvalCase, output: str, tool_success: bool | None
) -> tuple[float, bool, bool]:
    normalized = output.strip()
    if not normalized:
        return 0.0, False, False
    expected = (case.expected_output or "").strip()
    if expected:
        if expected.casefold() in normalized.casefold():
            correctness = 1.0
            success = True
        else:
            expected_tokens = set(re.findall(r"[a-z0-9_]+", expected.casefold()))
            actual_tokens = set(re.findall(r"[a-z0-9_]+", normalized.casefold()))
            overlap = (
                len(expected_tokens & actual_tokens) / max(1, len(expected_tokens))
                if expected_tokens
                else 0.0
            )
            correctness = round(min(0.49, overlap * 0.5), 4)
            success = False
    else:
        correctness = 1.0
        success = True
    tool_ok = True if tool_success is None else bool(tool_success)
    if case.expected_tool_calls and tool_success is False:
        tool_ok = False
    return correctness, bool(success and tool_ok), tool_ok


class EvalTaskType(StrEnum):
    CODE_GENERATION = "code_generation"
    DEBUGGING = "debugging"
    CODE_REVIEW = "code_review"
    TEST_GENERATION = "test_generation"
    ARCHITECTURE = "architecture"
    REPOSITORY_UNDERSTANDING = "repository_understanding"
    DOCUMENTATION = "documentation"


@dataclass(frozen=True)
class EvalCase:
    """A single evaluation case."""

    task_id: str
    task_type: EvalTaskType
    prompt: str
    expected_output: str | None = None
    test_commands: tuple[str, ...] = ()
    expected_tool_calls: tuple[str, ...] = ()
    max_tokens: int = 512
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class EvalResult:
    """Result of evaluating a single model on a single case."""

    task_id: str
    model_id: str
    provider: str
    success: bool
    correctness_score: float  # 0.0 - 1.0
    tool_success: bool  # Whether tool calls succeeded (if applicable)
    latency_ms: float
    cost_usd: float | None
    error_message: str | None
    output_hash: str | None  # SHA-256 of output, not the output itself

    def as_dict(self) -> dict[str, Any]:
        return {
            "task_id": self.task_id,
            "model_id": self.model_id,
            "provider": self.provider,
            "success": self.success,
            "correctness_score": self.correctness_score,
            "tool_success": self.tool_success,
            "latency_ms": self.latency_ms,
            "cost_usd": self.cost_usd,
            "error_message": self.error_message,
            "output_hash": self.output_hash,
        }


@dataclass(frozen=True)
class EvaluationResult:
    """Result of evaluating models on a set of tasks."""

    eval_id: str
    task_type: EvalTaskType
    results: tuple[EvalResult, ...]
    summary: dict[str, Any]
    created_at: str
    live: bool  # False = synthetic/mock, True = live with real credentials
    benchmark_version: str = BENCHMARK_VERSION

    def as_dict(self) -> dict[str, Any]:
        return {
            "eval_id": self.eval_id,
            "task_type": self.task_type.value,
            "benchmark_version": self.benchmark_version,
            "results": [r.as_dict() for r in self.results],
            "summary": self.summary,
            "created_at": self.created_at,
            "live": self.live,
        }


class EvaluationEngine:
    """Deterministic evaluation engine for model comparison.

    Uses mock/synthetic evaluations by default. Live evaluations require
    explicit user-provided credentials.
    """

    def __init__(
        self,
        models: list[dict[str, Any]],
        *,
        live_transport: LiveTransport | None = None,
        provider_configs: Mapping[str, Any] | None = None,
    ) -> None:
        """Initialize with available models.

        Args:
            models: List of dicts with keys: id, provider, quality, latency_ms
            live_transport: Optional transport for live provider calls. Tests
                inject a fake transport so no network calls are made.
            provider_configs: Provider configuration mapping used by the default
                provider-adapter transport for live evaluations.
        """
        self.models = models
        self.live_transport = live_transport
        self.provider_configs = dict(provider_configs or {})

    def evaluate(
        self,
        task_type: EvalTaskType,
        cases: list[EvalCase],
        model_ids: list[str] | None = None,
        *,
        live: bool = False,
        credentials: dict[str, str] | None = None,
        eval_id: str | None = None,
    ) -> EvaluationResult:
        """Run an evaluation.

        Args:
            task_type: Type of task being evaluated
            cases: List of evaluation cases
            model_ids: Models to evaluate (None = all available)
            live: Whether to use live provider calls (requires credentials)
            credentials: User-provided credentials for live evaluation

        Returns:
            EvaluationResult with deterministic/mock results unless live=True
            with credentials provided
        """
        if live and not credentials:
            raise ValueError("Live evaluation requires user-provided credentials")

        models_to_eval = model_ids or [m["id"] for m in self.models]

        results: list[EvalResult] = []
        for model_id in models_to_eval:
            model_info = next((m for m in self.models if m["id"] == model_id), None)
            if not model_info:
                continue

            for case in cases:
                result = self._evaluate_single(model_info, case, live=live, credentials=credentials)
                results.append(result)

        summary = self._compute_summary(results)

        case_digest = "|".join(case.task_id for case in cases)
        model_digest = "|".join(models_to_eval)
        digest = hashlib.sha256(
            f"{task_type.value}|{case_digest}|{model_digest}".encode()
        ).hexdigest()[:12]

        return EvaluationResult(
            eval_id=eval_id or f"eval_{task_type.value}_{digest}",
            task_type=task_type,
            results=tuple(results),
            summary=summary,
            created_at=datetime.now(UTC).isoformat(),
            live=live,
            benchmark_version=BENCHMARK_VERSION,
        )

    def _evaluate_single(
        self,
        model: dict[str, Any],
        case: EvalCase,
        *,
        live: bool,
        credentials: dict[str, str] | None,
    ) -> EvalResult:
        """Evaluate a single model on a single case."""
        if live:
            provider = str(model.get("provider") or "")
            credential = _resolve_credential(provider, credentials)
            if credential is None:
                return self._live_failure(
                    model,
                    case,
                    f"live evaluation requires credentials for provider: {provider or 'unknown'}",
                    latency_ms=0.0,
                )
            transport = self.live_transport or ProviderEvaluationTransport(self.provider_configs)
            started = time.perf_counter()
            try:
                if callable(transport):
                    raw = transport(model, case, credential)
                else:
                    raw = transport.complete(model, case, credential)
                completion = _coerce_completion(raw)
            except Exception as exc:
                elapsed = (time.perf_counter() - started) * 1000.0
                return self._live_failure(
                    model,
                    case,
                    _safe_error(exc, credential),
                    latency_ms=round(elapsed, 2),
                )
            elapsed = (time.perf_counter() - started) * 1000.0
            if completion.error:
                return self._live_failure(
                    model,
                    case,
                    _safe_error(LiveTransportError(completion.error), credential),
                    latency_ms=completion.latency_ms
                    if completion.latency_ms is not None
                    else round(elapsed, 2),
                    cost_usd=completion.cost_usd,
                )
            output = completion.output
            correctness, success, tool_success = _score_live_output(
                case, output, completion.tool_success
            )
            usage = completion.usage or {}
            cost_usd = completion.cost_usd
            if cost_usd is None:
                cost_usd = _estimate_cost(
                    model,
                    int(usage.get("prompt_tokens", 0) or 0),
                    int(usage.get("completion_tokens", 0) or 0),
                )
            error_message = None
            if not success:
                if not output.strip():
                    error_message = "live provider returned empty output"
                elif (
                    case.expected_output
                    and case.expected_output.casefold() not in output.casefold()
                ):
                    error_message = "live output did not match expected output"
                else:
                    error_message = "live tool call requirement not met"
            return EvalResult(
                task_id=case.task_id,
                model_id=str(model["id"]),
                provider=str(model["provider"]),
                success=success,
                correctness_score=round(correctness, 4),
                tool_success=tool_success,
                latency_ms=completion.latency_ms
                if completion.latency_ms is not None
                else round(elapsed, 2),
                cost_usd=cost_usd,
                error_message=error_message,
                output_hash=hashlib.sha256(output.encode("utf-8")).hexdigest() if output else None,
            )

        # Deterministic mock evaluation
        quality = model.get("quality", 0.5)
        latency_ms = model.get("latency_ms", 100.0)
        cost_usd = (
            model.get("price_in", 0.0) * (case.max_tokens / 1000.0)
            if model.get("price_in")
            else None
        )

        # Deterministic success based on quality
        digest = hashlib.sha256(f"{model['id']}:{case.task_id}".encode()).hexdigest()
        hash_val = int(digest[:8], 16) / 0xFFFFFFFF
        success = hash_val < quality
        correctness_score = quality if success else quality * 0.3
        tool_success = success and not case.expected_tool_calls  # Simplified

        return EvalResult(
            task_id=case.task_id,
            model_id=model["id"],
            provider=model["provider"],
            success=success,
            correctness_score=round(correctness_score, 4),
            tool_success=tool_success,
            latency_ms=latency_ms,
            cost_usd=cost_usd,
            error_message=None if success else "Mock evaluation failure",
            output_hash=hashlib.sha256(f"{model['id']}:{case.task_id}:output".encode()).hexdigest(),
        )

    def _live_failure(
        self,
        model: dict[str, Any],
        case: EvalCase,
        message: str,
        *,
        latency_ms: float,
        cost_usd: float | None = None,
    ) -> EvalResult:
        return EvalResult(
            task_id=case.task_id,
            model_id=str(model["id"]),
            provider=str(model["provider"]),
            success=False,
            correctness_score=0.0,
            tool_success=False,
            latency_ms=latency_ms,
            cost_usd=cost_usd,
            error_message=message[:500],
            output_hash=None,
        )

    def _compute_summary(self, results: list[EvalResult]) -> dict[str, Any]:
        """Compute summary statistics from results."""
        if not results:
            return {
                "total_cases": 0,
                "models_evaluated": 0,
                "avg_success_rate": 0.0,
                "avg_correctness": 0.0,
                "avg_latency_ms": 0.0,
                "total_cost_usd": None,
            }

        models = set(r.model_id for r in results)
        success_rates: dict[str, float] = {}
        correctness_scores: dict[str, float] = {}
        latencies: list[float] = []
        costs: list[float] = []

        for model_id in models:
            model_results = [r for r in results if r.model_id == model_id]
            if model_results:
                success_rates[model_id] = sum(1 for r in model_results if r.success) / len(
                    model_results
                )
                correctness_scores[model_id] = sum(
                    r.correctness_score for r in model_results
                ) / len(model_results)
                latencies.extend(r.latency_ms for r in model_results if r.latency_ms is not None)
                costs.extend(r.cost_usd for r in model_results if r.cost_usd is not None)

        return {
            "total_cases": len(results),
            "models_evaluated": len(models),
            "avg_success_rate": round(sum(success_rates.values()) / len(success_rates), 4)
            if success_rates
            else 0.0,
            "avg_correctness": round(sum(correctness_scores.values()) / len(correctness_scores), 4)
            if correctness_scores
            else 0.0,
            "avg_latency_ms": round(sum(latencies) / len(latencies), 2) if latencies else None,
            "total_cost_usd": round(sum(costs), 4) if costs else None,
            "best_model": max(success_rates, key=lambda k: success_rates[k])
            if success_rates
            else None,
        }


class BenchmarkSuite:
    """Pre-defined benchmark suites for common task types."""

    @staticmethod
    def coding_benchmark() -> list[EvalCase]:
        """Standard coding evaluation cases."""
        return [
            EvalCase(
                task_id="coding_fizzbuzz",
                task_type=EvalTaskType.CODE_GENERATION,
                prompt="Write a FizzBuzz program in Python that prints numbers 1-100.",
                expected_output="FizzBuzz",
                max_tokens=200,
            ),
            EvalCase(
                task_id="coding_sort",
                task_type=EvalTaskType.CODE_GENERATION,
                prompt="Write a Python function to sort a list of dictionaries by a given key.",
                max_tokens=300,
            ),
        ]

    @staticmethod
    def debugging_benchmark() -> list[EvalCase]:
        """Debugging evaluation cases."""
        return [
            EvalCase(
                task_id="debug_null_pointer",
                task_type=EvalTaskType.DEBUGGING,
                prompt=(
                    "Find and fix the bug: def foo(x): return x['key']  "
                    "# KeyError when x has no 'key'"
                ),
                max_tokens=200,
            ),
        ]

    @staticmethod
    def code_review_benchmark() -> list[EvalCase]:
        """Code review evaluation cases."""
        return [
            EvalCase(
                task_id="review_security",
                task_type=EvalTaskType.CODE_REVIEW,
                prompt=(
                    "Review this code for security issues: "
                    "def process(user_input): exec(user_input)"
                ),
                max_tokens=300,
            ),
        ]

    @staticmethod
    def all_benchmarks() -> list[EvalCase]:
        """All benchmark cases."""
        return (
            BenchmarkSuite.coding_benchmark()
            + BenchmarkSuite.debugging_benchmark()
            + BenchmarkSuite.code_review_benchmark()
        )
