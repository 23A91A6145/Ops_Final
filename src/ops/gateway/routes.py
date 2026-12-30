from __future__ import annotations

import asyncio
import hashlib
import json
import re
import time
import uuid
from collections.abc import AsyncGenerator, AsyncIterator
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from typing import Any, cast

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse, StreamingResponse

from ops import __version__
from ops.agents.approvals import ApprovalConflict, ApprovalError, ApprovalNotFound
from ops.agents.permissions import policy_from_rules
from ops.gate.cost_gate import CostEstimate, GateError, GateMode
from ops.gateway.errors import OpenAIHTTPError
from ops.gateway.state import (
    GatewayState,
    agent_run_key,
    studio_consent_key,
    studio_control_key,
)
from ops.gateway.studio import _has_secret, _require_csrf, _require_role, _session
from ops.index.retrieve import discover_index_paths, index_scope
from ops.optimizer.classifier import TaskClassification
from ops.optimizer.classifier import classify_task as optimizer_classify_task
from ops.optimizer.evaluator import (
    BENCHMARK_VERSION,
    BenchmarkSuite,
    EvalTaskType,
    EvaluationEngine,
)
from ops.optimizer.matcher import match_models_to_task
from ops.optimizer.router import ModelRouter, RoutingContext, RoutingPolicy
from ops.optimizer.scorer import compute_reliability_scores, rank_models
from ops.planner.deadline import Capacity, PlanPolicy, plan_schedule
from ops.planner.estimate import estimate_steps
from ops.providers.base import (
    ChatChunk,
    ChatMessage,
    ChatRequest,
    ChatResponse,
    ModelInfo,
    Provider,
    ProviderError,
)
from ops.providers.capabilities import (
    declared_model_capabilities,
    provider_capabilities,
)
from ops.quota.forecast import UsageSample, forecast_exhaustion
from ops.report.savings import build_savings_report
from ops.router.cascade import plan_cascade
from ops.router.classifier import Classification, TaskType, classify_task
from ops.router.lab import task_digest
from ops.router.policy import (
    VIRTUAL_MODELS,
    Candidate,
    Drop,
    _is_local,
    filter_candidates,
    score_candidates,
)
from ops.router.resilience import (
    RETRYABLE_KINDS,
    SAME_CANDIDATE_RETRYABLE,
    backoff_delay,
)
from ops.tasks.api import TaskCreate
from ops.telemetry.logging import StructuredLogger
from ops.uploads.api import UploadRequest

router = APIRouter()

RETRYABLE = RETRYABLE_KINDS


def _state(request: Request) -> GatewayState:
    return cast(GatewayState, request.app.state.gateway)


def _request_id(request: Request) -> str:
    return request.headers.get("x-request-id") or str(uuid.uuid4())


def _guard(request: Request, *, csrf: bool = False) -> None:
    state = _state(request)
    if not state.config.auth.enabled:
        return
    session = _session(state, request)
    if csrf:
        _require_csrf(state, request, session)


def _estimate_tokens(payload: ChatRequest) -> int:
    prompt_chars = sum(len(str(message.content or "")) for message in payload.messages)
    return max(1, prompt_chars // 4)


def _health_status_from_kind(kind: str) -> str:
    mapping = {
        "auth": "auth_failed",
        "rate_limit": "rate_limited",
        "quota_exhausted": "rate_limited",
        "timeout": "unreachable",
        "server": "unreachable",
        "unsupported_capability": "unsupported",
        "invalid": "unreachable",
        "unknown": "unknown",
    }
    return mapping.get(kind, "unknown")


async def _json_body(request: Request) -> dict[str, Any]:
    try:
        body = await request.json()
    except ValueError:
        return {}
    return body if isinstance(body, dict) else {}


def _as_int(value: object) -> int:
    if isinstance(value, bool):
        return 0
    if isinstance(value, (int, float)):
        return int(value)
    if isinstance(value, str):
        try:
            return int(value)
        except ValueError:
            return 0
    return 0


def _as_float_or_none(value: object) -> float | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        try:
            return float(value)
        except ValueError:
            return None
    return None


_UNIT_SECONDS = {"s": 1.0, "m": 60.0, "h": 3600.0, "d": 86400.0}


def deadline_epoch(value: str | float | int, *, now: float | None = None) -> float:
    """Parse an ISO timestamp, HH:MM, relative duration (``45m``), or epoch seconds/ms."""

    current = time.time() if now is None else float(now)
    text = str(value).strip()
    if re.fullmatch(r"-?\d+(?:\.\d+)?", text):
        epoch = float(text)
        return epoch / 1000.0 if abs(epoch) >= 1_000_000_000_000 else epoch
    match = re.fullmatch(r"(\d+(?:\.\d+)?)([smhd])", text, re.IGNORECASE)
    if match:
        return current + float(match.group(1)) * _UNIT_SECONDS[match.group(2).lower()]
    if re.fullmatch(r"\d{1,2}:\d{2}", text):
        hour, minute = (int(part) for part in text.split(":"))
        base = datetime.fromtimestamp(current, tz=UTC)
        target = base.replace(hour=hour % 24, minute=minute % 60, second=0, microsecond=0)
        if target.timestamp() <= current:
            target += timedelta(days=1)
        return target.timestamp()
    parsed_text = text[:-1] + "+00:00" if text.endswith("Z") else text
    try:
        parsed = datetime.fromisoformat(parsed_text)
    except ValueError as exc:
        raise ValueError(f"invalid deadline: {value}") from exc
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    return parsed.timestamp()


def _files_for_plan(
    state: GatewayState, payload: dict[str, Any], *, workspace_id: str | None = None
) -> list[tuple[str, int]]:
    raw = payload.get("files")
    files: list[tuple[str, int]] = []
    if isinstance(raw, list):
        for item in raw[:200]:
            if isinstance(item, dict):
                files.append((str(item.get("path", "")), max(0, _as_int(item.get("size", 0)))))
    if files:
        return files
    root_text = str(payload.get("project_root") or "").strip()
    if not root_text:
        return files
    try:
        root = state.tasks.resolve_project_root(root_text, workspace_id=workspace_id)
    except ValueError:
        return files
    for path in sorted(root.rglob("*"))[:200]:
        if path.is_file():
            try:
                files.append((str(path.relative_to(root)), path.stat().st_size))
            except (OSError, ValueError):
                continue
    return files


def _all_models(state: GatewayState) -> list[ModelInfo]:
    merged: dict[str, ModelInfo] = {}
    for model in state.catalog.list_models():
        merged[model.id] = model
    for model in state.registry.models():
        merged.setdefault(model.id, model)
    return sorted(merged.values(), key=lambda item: (item.provider, item.id))


def _capacities(state: GatewayState, *, now: float) -> list[Capacity]:
    capacities: list[Capacity] = []
    for model in _all_models(state):
        config = state.config.providers.get(model.provider)
        if config is None or not config.enabled:
            continue
        remaining = state.tracker.remaining(model.provider, model.id, now=now)
        request_limit = _as_float_or_none(remaining.get("requests_limit"))
        token_limit = _as_float_or_none(remaining.get("tokens_limit"))
        requests_remaining = (
            max(0, int(request_limit) - _as_int(remaining.get("requests_used")))
            if request_limit is not None
            else None
        )
        tokens_used = _as_float_or_none(remaining.get("tokens_used")) or 0.0
        tokens_remaining = (
            max(0, int(max(0.0, token_limit - tokens_used))) if token_limit is not None else None
        )
        capacities.append(
            Capacity(
                provider=model.provider,
                model=model.id,
                free=bool(model.free),
                price_in_usd_per_1k=float(model.price_in or 0.0),
                price_out_usd_per_1k=float(model.price_out or 0.0),
                latency_ms=float(model.latency_ms),
                quality=float(model.quality),
                requests_remaining=requests_remaining,
                tokens_remaining=tokens_remaining,
                reset_at=_as_float_or_none(remaining.get("next_reset")),
                available=bool(remaining.get("available")),
                local=_is_local(model.provider, config.base_url or ""),
                trains_on_prompts=state.privacy.policy_for(model.provider).policy.value,
            )
        )
    return capacities


def _plan_policy(state: GatewayState, payload: dict[str, Any]) -> PlanPolicy:
    gate = state.cost_gate
    session = payload.get("session_id")
    session_id = str(session) if session else None
    return PlanPolicy(
        free_only=gate.mode == GateMode.FREE_ONLY,
        require_paid_consent=gate.mode == GateMode.ASK_BEFORE_PAID,
        paid_consent=bool(session_id and gate.has_consent(session_id)),
        daily_paid_cap_usd=gate.daily_cap_usd,
        spent_today_usd=gate.spent_today(),
        private=bool(payload.get("private")),
    )


def _reason(candidate: Candidate, switches: list[str]) -> str:
    base = candidate.reason
    if switches:
        return f"{base}; switched after {', '.join(switches)}"
    return base


def _apply_studio_controls(
    state: GatewayState,
    payload: ChatRequest,
    session_id: str | None,
    workspace_id: str | None,
) -> None:
    if not session_id:
        return
    control = state.studio_controls.get(studio_control_key(workspace_id, session_id))
    if not control:
        return
    if control.get("paused"):
        raise OpenAIHTTPError(
            409,
            "this Studio session is paused; resume it before sending more work",
            code="session_paused",
        )
    ops = dict(payload.ops or {})
    force = control.get("force_switch")
    if isinstance(force, str) and force:
        ops["pin"] = force
        control.pop("force_switch", None)
        state.save_studio_control(workspace_id, session_id, control)
    elif isinstance(control.get("pinned_model"), str):
        ops.setdefault("pin", control["pinned_model"])
    payload.ops = ops


def _headers(candidate: Candidate, reason: str, request_id: str, task_type: str) -> dict[str, str]:
    return {
        "x-request-id": request_id,
        "x-ops-model": candidate.model,
        "x-ops-task": task_type,
        "x-ops-reason": reason.replace("\n", " ")[:300],
    }


def _rate_limit_headers(rate_limit: dict[str, Any] | None) -> dict[str, str]:
    if not rate_limit:
        return {}
    result: dict[str, str] = {}
    if "remaining_requests" in rate_limit:
        result["x-ratelimit-remaining-requests"] = str(rate_limit["remaining_requests"])
    if "reset_requests_seconds" in rate_limit:
        result["x-ratelimit-reset-requests"] = str(rate_limit["reset_requests_seconds"])
    if "retry_after_seconds" in rate_limit:
        result["retry-after"] = str(rate_limit["retry_after_seconds"])
    return result


def _response_payload(
    payload: ChatRequest,
    response: ChatResponse,
    verification: dict[str, Any] | None = None,
) -> dict[str, Any]:
    return {
        "id": response.id,
        "object": "chat.completion",
        "created": response.created,
        "model": payload.model,
        "choices": [
            {
                "index": choice.index,
                "message": choice.message,
                "logprobs": None,
                "finish_reason": choice.finish_reason,
            }
            for choice in response.choices
        ],
        "usage": response.usage.model_dump(),
        "ops": {
            "provider": response.provider,
            "model": response.provider_model,
            "reason": response.reason,
            "switches": response.switches,
            "rate_limit": response.rate_limit,
            "deadline": payload.deadline,
            "verification": verification,
            "attempts": response.attempts,
            "retries": response.retries,
        },
    }


def _chunk_payload(
    chunk: ChatChunk,
    alias: str,
    candidate: Candidate,
    reason: str,
    switches: list[str],
    attempts: int = 1,
) -> dict[str, Any]:
    result: dict[str, Any] = {
        "id": chunk.id,
        "object": "chat.completion.chunk",
        "created": chunk.created,
        "model": alias,
        "choices": chunk.choices,
        "ops": {
            "provider": chunk.provider,
            "model": chunk.provider_model,
            "selected": candidate.model,
            "reason": reason,
            "switches": list(switches),
            "attempts": attempts,
            "retries": max(0, attempts - 1),
        },
    }
    if chunk.usage is not None:
        result["usage"] = chunk.usage.model_dump()
    if chunk.error_kind:
        result["error"] = {
            "message": "upstream stream failed",
            "type": "server_error",
            "param": None,
            "code": chunk.error_kind,
        }
    return result


def _sse(value: dict[str, Any] | str) -> bytes:
    data = value if isinstance(value, str) else json.dumps(value, separators=(",", ":"))
    return f"data: {data}\n\n".encode()


async def _chat_with_resilience(
    state: GatewayState,
    provider: Provider,
    payload: ChatRequest,
    candidate: Candidate,
    logger: StructuredLogger,
) -> ChatResponse:
    config = state.config.router
    retries = 0
    while True:
        try:
            response = await provider.chat(payload, candidate.model)
        except ProviderError as exc:
            logger.warning(
                "provider_chat_failed",
                provider=exc.provider,
                model=exc.model,
                kind=exc.kind,
                status=exc.status_code,
                attempt=retries + 1,
            )
            if exc.retry_after:
                state.tracker.block(exc.provider, exc.model, exc.retry_after)
            if exc.kind in RETRYABLE and state.breaker.record_failure(
                candidate.provider, candidate.model
            ):
                logger.warning(
                    "circuit_opened",
                    provider=candidate.provider,
                    model=candidate.model,
                    cooldown_seconds=config.circuit_cooldown_seconds,
                )
            if (
                exc.kind in SAME_CANDIDATE_RETRYABLE
                and exc.retry_after is None
                and retries < config.max_retries
            ):
                delay = backoff_delay(
                    retries,
                    base_seconds=config.retry_backoff_seconds,
                    max_seconds=config.retry_backoff_max_seconds,
                )
                retries += 1
                if delay > 0:
                    await state.sleeper(delay)
                continue
            exc.attempts = retries + 1
            exc.retries = retries
            raise
        state.breaker.record_success(candidate.provider, candidate.model)
        response.attempts = retries + 1
        response.retries = retries
        return response


async def _complete(
    state: GatewayState,
    payload: ChatRequest,
    candidates: list[Candidate],
    logger: StructuredLogger,
) -> tuple[Candidate, ChatResponse]:
    switches: list[str] = []
    circuit_blocked = 0
    for index, candidate in enumerate(candidates):
        if not state.breaker.allow(candidate.provider, candidate.model):
            switches.append(f"{candidate.model}:circuit_open")
            circuit_blocked += 1
            continue
        provider = state.registry.get(candidate.provider)
        if not state.tracker.admit(candidate.provider, candidate.model):
            if index + 1 < len(candidates):
                switches.append(f"{candidate.model}:concurrency")
                continue
            raise ProviderError(
                "server_error",
                "all candidates are busy",
                status_code=503,
                provider="ops",
            )
        try:
            response = await _chat_with_resilience(state, provider, payload, candidate, logger)
        except ProviderError as exc:
            if exc.kind in RETRYABLE and index + 1 < len(candidates):
                switches.append(f"{candidate.model}:{exc.kind}")
                continue
            raise
        finally:
            state.tracker.release(candidate.provider, candidate.model)
        response.reason = _reason(candidate, switches)
        response.switches = switches
        tracker_headers = _rate_limit_headers(response.rate_limit)
        state.tracker.record(
            candidate.provider,
            candidate.model,
            prompt_tokens=response.usage.prompt_tokens,
            completion_tokens=response.usage.completion_tokens,
            headers=tracker_headers,
        )
        return candidate, response
    if circuit_blocked:
        raise ProviderError(
            "server_error", "all candidates circuit-open", status_code=503, provider="ops"
        )
    raise ProviderError("server_error", "all candidates failed", status_code=502, provider="ops")


def _verify_request(payload: ChatRequest) -> dict[str, Any] | None:
    raw = (payload.ops or {}).get("verify")
    return raw if isinstance(raw, dict) else None


async def _run_verification(
    state: GatewayState, payload: ChatRequest, workspace_id: str | None
) -> dict[str, Any] | None:
    raw = _verify_request(payload)
    if raw is None:
        return None
    try:
        root = state.tasks.resolve_project_root(
            str(raw.get("project_root", ".")), workspace_id=workspace_id
        )
    except ValueError as exc:
        raise OpenAIHTTPError(400, str(exc), code="invalid_verification_root") from exc
    checks = raw.get("checks") or state.config.verifier.default_checks
    if not isinstance(checks, list):
        raise OpenAIHTTPError(400, "verification checks must be a list", code="invalid_checks")
    report = await asyncio.to_thread(
        state.verifier.verify_project,
        root,
        checks=[str(item) for item in checks],
    )
    return report.as_dict()


async def _complete_cascade(
    state: GatewayState,
    payload: ChatRequest,
    candidates: list[Candidate],
    classification: Classification,
    logger: StructuredLogger,
    workspace_id: str | None,
) -> tuple[Candidate, ChatResponse, dict[str, Any] | None, list[str]]:
    switches: list[str] = []
    circuit_blocked = 0
    for index, candidate in enumerate(candidates):
        provider = state.registry.get(candidate.provider)
        if not state.breaker.allow(candidate.provider, candidate.model):
            switches.append(f"{candidate.model}:circuit_open")
            circuit_blocked += 1
            continue
        if not state.tracker.admit(candidate.provider, candidate.model):
            if index + 1 < len(candidates):
                switches.append(f"{candidate.model}:concurrency")
                continue
            raise ProviderError(
                "server_error", "all candidates are busy", status_code=503, provider="ops"
            )
        try:
            response = await _chat_with_resilience(state, provider, payload, candidate, logger)
        except ProviderError as exc:
            state.bandit.update(classification.task_type.value, candidate.model, False)
            if exc.kind in RETRYABLE and index + 1 < len(candidates):
                switches.append(f"{candidate.model}:{exc.kind}")
                continue
            raise
        finally:
            state.tracker.release(candidate.provider, candidate.model)
        state.tracker.record(
            candidate.provider,
            candidate.model,
            prompt_tokens=response.usage.prompt_tokens,
            completion_tokens=response.usage.completion_tokens,
            headers=_rate_limit_headers(response.rate_limit),
        )
        verification = await _run_verification(state, payload, workspace_id)
        success = bool(verification is None or verification.get("passed"))
        state.bandit.update(classification.task_type.value, candidate.model, success)
        state.bandit.save(state.config.storage.bandit_stats)
        response.reason = _reason(candidate, switches)
        if not success:
            summary = (
                str(verification.get("summary", "verifier failed"))
                if verification
                else "verifier failed"
            )
            response.reason = f"{response.reason}; verifier failed: {summary[:120]}"
            if index + 1 < len(candidates):
                switches.append(f"{candidate.model}:verifier_failed")
                continue
        response.switches = switches
        return candidate, response, verification, switches
    if circuit_blocked:
        raise ProviderError(
            "server_error", "all candidates circuit-open", status_code=503, provider="ops"
        )
    raise ProviderError("server_error", "all candidates failed", status_code=502, provider="ops")


async def _prepare_stream(
    state: GatewayState,
    payload: ChatRequest,
    candidates: list[Candidate],
    logger: StructuredLogger,
) -> tuple[Candidate, ChatChunk, AsyncGenerator[ChatChunk, None], list[str], bool, int]:
    switches: list[str] = []
    circuit_blocked = 0
    config = state.config.router
    for index, candidate in enumerate(candidates):
        if not state.breaker.allow(candidate.provider, candidate.model):
            switches.append(f"{candidate.model}:circuit_open")
            circuit_blocked += 1
            continue
        if not state.tracker.admit(candidate.provider, candidate.model):
            if index + 1 < len(candidates):
                switches.append(f"{candidate.model}:concurrency")
                continue
            raise ProviderError(
                "server_error", "all stream candidates are busy", status_code=503, provider="ops"
            )
        admitted = True
        provider = state.registry.get(candidate.provider)
        retries = 0
        while True:
            stream = provider.stream(payload, candidate.model)
            try:
                first = await anext(stream)
            except StopAsyncIteration as exc:
                state.tracker.release(candidate.provider, candidate.model)
                raise ProviderError(
                    "server_error",
                    "provider returned an empty stream",
                    status_code=502,
                    provider=candidate.provider,
                    model=candidate.model,
                ) from exc
            except ProviderError as exc:
                logger.warning(
                    "provider_stream_failed",
                    provider=exc.provider,
                    model=exc.model,
                    kind=exc.kind,
                    status=exc.status_code,
                    attempt=retries + 1,
                )
                if exc.retry_after:
                    state.tracker.block(exc.provider, exc.model, exc.retry_after)
                if exc.kind in RETRYABLE and state.breaker.record_failure(
                    candidate.provider, candidate.model
                ):
                    logger.warning(
                        "circuit_opened",
                        provider=candidate.provider,
                        model=candidate.model,
                        cooldown_seconds=config.circuit_cooldown_seconds,
                    )
                await stream.aclose()
                if (
                    exc.kind in SAME_CANDIDATE_RETRYABLE
                    and exc.retry_after is None
                    and retries < config.max_retries
                ):
                    delay = backoff_delay(
                        retries,
                        base_seconds=config.retry_backoff_seconds,
                        max_seconds=config.retry_backoff_max_seconds,
                    )
                    retries += 1
                    if delay > 0:
                        await state.sleeper(delay)
                    continue
                if exc.kind in RETRYABLE and index + 1 < len(candidates):
                    switches.append(f"{candidate.model}:{exc.kind}")
                    state.tracker.release(candidate.provider, candidate.model)
                    break
                state.tracker.release(candidate.provider, candidate.model)
                raise
            state.breaker.record_success(candidate.provider, candidate.model)
            return candidate, first, stream, switches, admitted, retries + 1
    if circuit_blocked:
        raise ProviderError(
            "server_error", "all stream candidates circuit-open", status_code=503, provider="ops"
        )
    raise ProviderError(
        "server_error", "all stream candidates failed", status_code=502, provider="ops"
    )


@router.get("/healthz")
async def healthz(request: Request) -> dict[str, Any]:
    state = _state(request)
    return {
        "status": "ok",
        "version": __version__,
        "providers": state.registry.enabled(),
        "catalog_models": state.catalog.count(),
        "time": int(time.time()),
    }


@router.get("/health")
async def health(request: Request) -> dict[str, Any]:
    return await healthz(request)


@router.get("/v1/ops/version")
async def version() -> dict[str, Any]:
    return {
        "version": __version__,
        "name": "ops-adaptive-model-optimizer",
        "api": "openai-compatible",
        "opencode_legacy_config": "opencode.jsonc.example",
        "opencode_v2_config": "opencode.v2.jsonc.example",
    }


@router.get("/v1/ops/status")
async def ops_status(request: Request) -> dict[str, Any]:
    state = _state(request)
    _guard(request)
    session = _session(state, request, required=False)
    workspace_id = session.user.workspace_id if session else None
    session_id = request.query_params.get("session_id") or "studio-live"
    control = state.studio_controls.get(studio_control_key(workspace_id, session_id)) or {}
    pinned = control.get("pinned_model")
    return {
        **await healthz(request),
        "quota": state.tracker.snapshot(),
        "providers_detail": state.registry.health(),
        "mode": state.cost_gate.mode.value,
        "gate": state.cost_gate.snapshot(workspace_id=workspace_id),
        "session_id": session_id,
        "paused": bool(control.get("paused")),
        "pinned_model": pinned if isinstance(pinned, str) else None,
    }


@router.get("/v1/ops/decisions")
async def decisions(request: Request) -> dict[str, Any]:
    state = _state(request)
    session = _session(state, request, required=False)
    workspace_id = session.user.workspace_id if session and state.config.auth.enabled else None
    query = request.query_params
    limit = int(query.get("limit") or 50)
    session_id = query.get("session_id")
    request_id = query.get("request_id")
    if session_id:
        entries = state.decisions.session(session_id, limit=limit, workspace_id=workspace_id)
    elif request_id:
        entries = state.decisions.request(request_id, workspace_id=workspace_id)
    else:
        entries = state.decisions.latest(count=limit, workspace_id=workspace_id)
    return {"count": len(entries), "decisions": list(reversed(entries))}


@router.post("/v1/ops/verify")
async def verify_project(request: Request, payload: dict[str, Any]) -> dict[str, Any]:
    _guard(request, csrf=True)
    state = _state(request)
    session = _session(state, request, required=False)
    workspace_id = session.user.workspace_id if session and state.config.auth.enabled else None
    if any(key in payload for key in ("command", "argv", "shell")):
        raise OpenAIHTTPError(
            400, "arbitrary verification commands are not accepted", code="invalid_checks"
        )
    try:
        root = state.tasks.resolve_project_root(
            str(payload.get("project_root", ".")),
            workspace_id=workspace_id,
        )
    except ValueError as exc:
        raise OpenAIHTTPError(400, str(exc), code="invalid_verification_root") from exc
    checks = payload.get("checks") or state.config.verifier.default_checks
    if not isinstance(checks, list):
        raise OpenAIHTTPError(400, "checks must be a list", code="invalid_checks")
    report = await asyncio.to_thread(
        state.verifier.verify_project,
        root,
        checks=[str(item) for item in checks],
    )
    return report.as_dict()


@router.get("/v1/models")
async def models(request: Request) -> dict[str, Any]:
    state = _state(request)
    data: list[dict[str, Any]] = []
    for alias in sorted(VIRTUAL_MODELS):
        data.append(
            {
                "id": alias,
                "object": "model",
                "created": 0,
                "owned_by": "ops",
                "free": True,
                "virtual": True,
            }
        )
    seen: set[str] = set()
    all_models = list(state.catalog.list_models()) + list(state.registry.models())
    for info in all_models:
        if info.id in seen:
            continue
        seen.add(info.id)
        if state.config.mode.free_only and not info.free:
            continue
        provider_config = state.config.providers.get(info.provider)
        data.append(
            {
                "id": info.id,
                "object": "model",
                "created": 0,
                "owned_by": info.provider,
                "free": info.free,
                "tools": info.tools,
                "feedback_possible": info.feedback_possible,
                "context_window": info.context_window,
                "capabilities": declared_model_capabilities(provider_config, info),
                "fetched_at": info.fetched_at,
                "source_url": info.source_url,
                "virtual": False,
            }
        )
    return {"object": "list", "data": data}


@router.get("/v1/ops/providers/{name}/health")
async def provider_health(request: Request, name: str) -> dict[str, Any]:
    """Digest-checked provider health: config-only by default, live probe when ?live=true."""
    state = _state(request)
    config = state.config.providers.get(name)
    if config is None:
        raise OpenAIHTTPError(404, f"unknown provider: {name}", code="not_found")
    live = str(request.query_params.get("live", "")).lower() == "true"
    provider = state.registry.get(name) if config.enabled else None
    base: dict[str, Any] = {
        "provider": name,
        "enabled": config.enabled,
        "key_present": _has_secret(state, name),
        "base_url": config.base_url,
        "kind": config.kind,
        "live": False,
        "status": "configured",
        "capabilities": provider_capabilities(config),
        "is_estimate": True,
    }
    if provider is None:
        base["message"] = "provider is disabled"
        return base
    if not live:
        base["message"] = "configuration only; add ?live=true to probe connectivity"
        return base
    try:
        models = await asyncio.wait_for(
            provider.list_models(), timeout=min(config.timeout_seconds, 8.0)
        )
        base["live"] = True
        base["status"] = "connected"
        base["model_count"] = len(models)
        base["models_written"] = len(models)
        base["is_estimate"] = False
        state.catalog.upsert_many(models)
    except ProviderError as exc:
        state.logger.warning("provider_health_failed", provider=name, kind=exc.kind)
        base["live"] = True
        base["status"] = _health_status_from_kind(exc.kind)
        base["error_kind"] = exc.kind
        base["message"] = exc.public_message()
        if exc.retry_after is not None:
            base["retry_after_seconds"] = exc.retry_after
    except TimeoutError:
        base["live"] = True
        base["status"] = "unreachable"
        base["message"] = "provider probe timed out"
    except Exception as exc:  # noqa: BLE001
        state.logger.warning("provider_health_error", provider=name, error=str(exc)[:200])
        base["live"] = True
        base["status"] = "error"
        base["message"] = "provider probe failed"
    return base


def _optimizer_models(state: GatewayState, model_ids: object) -> list[ModelInfo]:
    models = list(state.registry.models())
    if isinstance(model_ids, list) and model_ids:
        wanted = {str(item) for item in model_ids}
        models = [model for model in models if model.id in wanted]
    return models


def _optimizer_classify(body: dict[str, Any]) -> TaskClassification:
    modalities = body.get("modalities") or ("text",)
    try:
        return optimizer_classify_task(
            task_description=str(body.get("task_description") or ""),
            tools=body.get("tools") or None,
            expected_output_format=body.get("expected_output_format"),
            modalities=tuple(str(item) for item in modalities),
            user_preferences=body.get("user_preferences") or {},
        )
    except Exception as exc:  # noqa: BLE001
        raise OpenAIHTTPError(
            400,
            f"classification failed: {str(exc)[:200]}",
            error_type="invalid_request_error",
        ) from exc


def _optimizer_token_estimate(body: dict[str, Any]) -> int | None:
    value = _as_int(body.get("estimated_input_tokens"))
    return value if value > 0 else None


def _optimizer_quota_score(state: GatewayState, info: ModelInfo) -> float:
    try:
        result = state.tracker.remaining(info.provider, info.id)
    except Exception:  # noqa: BLE001
        return 0.5
    if isinstance(result, dict):
        return 1.0 if result.get("available") else 0.0
    return 0.5


@router.post("/v1/ops/optimizer/classify")
async def optimizer_classify(request: Request) -> dict[str, Any]:
    """Classify a task for model selection."""
    state = _state(request)
    _session(state, request, required=False)
    body = await _json_body(request)
    return _optimizer_classify(body).as_dict()


@router.post("/v1/ops/optimizer/match")
async def optimizer_match(request: Request) -> dict[str, Any]:
    """Match models to a classified task."""
    state = _state(request)
    _session(state, request, required=False)
    body = await _json_body(request)
    classification = _optimizer_classify(body)
    models = _optimizer_models(state, body.get("model_ids"))
    matches = match_models_to_task(
        models, classification, estimated_input_tokens=_optimizer_token_estimate(body)
    )
    return {
        "classification": classification.as_dict(),
        "matches": [m.model_id for m in matches if m.eligible],
        "matches_detail": [
            {
                "model_id": m.model_id,
                "provider": m.provider,
                "eligible": m.eligible,
                "match_score": round(m.match_score, 4),
                "exclusion_reasons": list(m.exclusion_reasons),
                "context_fits": m.context_fits,
                "context_utilization": round(m.context_utilization, 4),
            }
            for m in matches
        ],
    }


@router.post("/v1/ops/optimizer/score")
async def optimizer_score(request: Request) -> dict[str, Any]:
    """Score models for a classified task."""
    state = _state(request)
    session = _session(state, request, required=False)
    body = await _json_body(request)
    classification = _optimizer_classify(body)
    models = _optimizer_models(state, body.get("model_ids"))
    matches = match_models_to_task(
        models, classification, estimated_input_tokens=_optimizer_token_estimate(body)
    )
    models_by_id = {info.id: info for info in models}
    quota_scores = {info.id: _optimizer_quota_score(state, info) for info in models}
    reliability_scores = compute_reliability_scores(
        state.evaluation_store, workspace_id=_evaluation_workspace(state, session)
    )
    scores = rank_models(
        matches,
        models_by_id,
        classification,
        quota_scores=quota_scores,
        reliability_scores=reliability_scores,
    )
    return {
        "classification": classification.as_dict(),
        "scores": [score.as_dict() for score in scores],
    }


@router.get("/v1/ops/optimizer/decisions")
async def optimizer_decisions(request: Request) -> dict[str, Any]:
    """Get routing decision history recorded by optimizer routes."""
    _guard(request)
    state = _state(request)
    session = _session(state, request, required=False)
    workspace_id = session.user.workspace_id if session and state.config.auth.enabled else None
    query = request.query_params
    limit = max(1, min(200, _as_int(query.get("limit")) or 50))
    session_id = query.get("session_id")
    request_id = query.get("request_id")
    if session_id:
        entries = state.decisions.session(session_id, limit=limit, workspace_id=workspace_id)
    elif request_id:
        entries = state.decisions.request(request_id, workspace_id=workspace_id)
    else:
        entries = list(reversed(state.decisions.latest(count=limit, workspace_id=workspace_id)))
    return {"count": len(entries), "decisions": entries}


@router.post("/v1/ops/optimizer/route")
async def optimizer_route(request: Request) -> dict[str, Any]:
    """Route a task to the best available model; optionally execute it with fallback."""
    _guard(request)
    state = _state(request)
    session = _session(state, request, required=False)
    body = await _json_body(request)
    policy_name = str(body.get("policy") or RoutingPolicy.AUTO.value)
    try:
        policy = RoutingPolicy(policy_name)
    except ValueError as exc:
        raise OpenAIHTTPError(400, f"unknown policy: {policy_name}", code="invalid_policy") from exc
    task_description = str(body.get("task_description") or "")
    modalities = body.get("modalities") or ("text",)
    context = RoutingContext(
        task_description=task_description,
        messages=[{"role": "user", "content": task_description}],
        tools=body.get("tools") or None,
        expected_output_format=body.get("expected_output_format"),
        modalities=tuple(str(item) for item in modalities),
        user_preferences=body.get("user_preferences") or {},
        estimated_input_tokens=_optimizer_token_estimate(body),
        preferred_model=body.get("preferred_model"),
        policy=policy,
        max_cost=_as_float_or_none(body.get("max_cost")),
        max_latency_ms=_as_float_or_none(body.get("max_latency_ms")),
        allow_fallback=bool(body.get("allow_fallback", True)),
        max_fallback_attempts=max(1, _as_int(body.get("max_fallback_attempts")) or 3),
    )
    workspace_id = session.user.workspace_id if session and state.config.auth.enabled else None
    model_router = ModelRouter(
        models=_optimizer_models(state, body.get("model_ids")),
        tracker=state.tracker,
        default_policy=policy,
        reliability_scores=compute_reliability_scores(
            state.evaluation_store, workspace_id=workspace_id
        ),
    )
    decision = model_router.route(context)
    execute = bool(body.get("execute", False))
    request_id = _request_id(request)
    session_id = str(body.get("session_id") or "").strip() or None
    if execute and state.auth.has_users():
        _require_role(state, session, "developer")

    router_classification = _optimizer_router_classification(decision.classification)
    candidates = [
        Candidate(
            provider=score.provider,
            model=score.model_id,
            reason=score.explanation,
            score=score.total_score,
        )
        for score in decision.eligible_models
        if score.hard_requirements_met
    ]
    dropped: list[Drop] = []
    for item in decision.excluded_models:
        raw_reasons = item.get("reasons")
        reasons = (
            [str(reason) for reason in raw_reasons if reason is not None]
            if isinstance(raw_reasons, (list, tuple))
            else []
        )
        dropped.append(
            Drop(
                provider=str(item.get("provider", "")),
                model=str(item.get("model_id", "")),
                reason=", ".join(reasons),
            )
        )
    execution: dict[str, Any] | None = None
    selected_candidate: Candidate | None = None
    if execute:
        if not candidates:
            reason = decision.fallback_reason or "no eligible candidate for routing"
            state.decisions.record(
                request_id=request_id,
                requested_model=context.preferred_model or "auto",
                classification=router_classification,
                candidates=[],
                selected=None,
                reason=reason,
                dropped=dropped,
                session_id=session_id,
                workspace_id=workspace_id,
                tokens=decision.classification.estimated_input_tokens,
                attempts=0,
                retries=0,
            )
            raise OpenAIHTTPError(409, reason, code="no_eligible_model")
        payload = _optimizer_chat_request(body, task_description, context.preferred_model)
        ordered = _optimizer_execution_order(decision)
        if policy == RoutingPolicy.MANUAL and not decision.fallback_used:
            ordered = [score for score in ordered if score.model_id == decision.selected_model]
        ordered_candidates = [
            Candidate(
                provider=score.provider,
                model=score.model_id,
                reason=score.explanation,
                score=score.total_score,
            )
            for score in ordered
        ]
        sequenced = _optimizer_execution_candidates(ordered_candidates, policy)
        if not context.allow_fallback:
            sequenced = sequenced[:1]
        else:
            sequenced = sequenced[: 1 + context.max_fallback_attempts]
        switches: list[str] = []
        failures: list[dict[str, Any]] = []
        total_attempts = 0
        total_retries = 0
        response: ChatResponse | None = None
        for index, candidate in enumerate(sequenced):
            if not state.breaker.allow(candidate.provider, candidate.model):
                switches.append(f"{candidate.model}:circuit_open")
                continue
            provider = state.registry.get(candidate.provider)
            if not state.tracker.admit(candidate.provider, candidate.model):
                switches.append(f"{candidate.model}:concurrency")
                continue
            try:
                response = await _chat_with_resilience(
                    state, provider, payload, candidate, state.logger
                )
            except ProviderError as exc:
                call_attempts = max(1, int(exc.attempts))
                total_attempts += call_attempts
                total_retries += max(0, int(exc.retries))
                failures.append(
                    {
                        "provider": candidate.provider,
                        "model": candidate.model,
                        "kind": exc.kind,
                        "message": exc.public_message(),
                    }
                )
                if exc.kind in RETRYABLE and index + 1 < len(sequenced) and context.allow_fallback:
                    switches.append(f"{candidate.model}:{exc.kind}")
                    continue
                reason = f"{candidate.model} failed ({exc.kind})"
                state.decisions.record(
                    request_id=request_id,
                    requested_model=context.preferred_model or "auto",
                    classification=router_classification,
                    candidates=candidates,
                    selected=None,
                    reason=reason,
                    plain_reason=f"Routing execution failed: {reason}",
                    dropped=dropped,
                    session_id=session_id,
                    workspace_id=workspace_id,
                    switches=switches,
                    tokens=decision.classification.estimated_input_tokens,
                    attempts=total_attempts,
                    retries=total_retries,
                )
                raise
            finally:
                state.tracker.release(candidate.provider, candidate.model)
            total_attempts += max(1, int(response.attempts or 1))
            total_retries += max(0, int(response.retries or 0))
            selected_candidate = candidate
            break
        if response is None or selected_candidate is None:
            reason = (
                "; ".join(f"{item['model']}:{item['kind']}" for item in failures)
                or "all routed candidates unavailable"
            )
            state.decisions.record(
                request_id=request_id,
                requested_model=context.preferred_model or "auto",
                classification=router_classification,
                candidates=candidates,
                selected=None,
                reason=reason,
                plain_reason=f"Routing execution failed: {reason}",
                dropped=dropped,
                session_id=session_id,
                workspace_id=workspace_id,
                switches=switches,
                tokens=decision.classification.estimated_input_tokens,
                attempts=max(1, total_attempts),
                retries=total_retries,
            )
            raise ProviderError(
                "server_error",
                f"all routed candidates failed: {reason}",
                status_code=502,
                provider="ops",
            )
        if decision.selected_model != selected_candidate.model:
            model_info = state.registry.find_model(selected_candidate.model)
            fallback_reason = decision.fallback_reason or (
                "; ".join(f"{item['model']} failed ({item['kind']})" for item in failures)
                or f"selected {selected_candidate.model}"
            )
            estimated_latency = model_info.latency_ms if model_info else None
            estimated_cost = None
            if model_info and model_info.price_in is not None and model_info.price_out is not None:
                estimated_cost = (
                    decision.classification.estimated_input_tokens / 1000.0
                ) * model_info.price_in + (
                    decision.classification.estimated_output_tokens / 1000.0
                ) * model_info.price_out
            decision = replace(
                decision,
                selected_model=selected_candidate.model,
                selected_provider=selected_candidate.provider,
                selected_model_info=model_info,
                fallback_used=True,
                fallback_reason=fallback_reason,
                estimated_cost=estimated_cost,
                estimated_latency_ms=estimated_latency,
                explanation=(
                    f"Selected {selected_candidate.model} ({selected_candidate.provider}); "
                    f"fallback: {fallback_reason}"
                ),
            )
        execution = {
            "request_id": request_id,
            "provider": selected_candidate.provider,
            "model": selected_candidate.model,
            "provider_model": response.provider_model,
            "attempts": max(1, total_attempts),
            "retries": total_retries,
            "switches": switches,
            "usage": response.usage.model_dump() if response else {},
            "content": (
                str(response.choices[0].message.get("content", ""))
                if response and response.choices
                else None
            ),
            "finish_reason": (
                response.choices[0].finish_reason if response and response.choices else None
            ),
            "failures": failures,
        }
        state.decisions.record(
            request_id=request_id,
            requested_model=context.preferred_model or "auto",
            classification=router_classification,
            candidates=candidates,
            selected=selected_candidate,
            reason=selected_candidate.reason,
            plain_reason=(
                f"Executed {selected_candidate.model} via {selected_candidate.provider}"
                + (f"; fallback: {decision.fallback_reason}" if decision.fallback_used else "")
            ),
            dropped=dropped,
            session_id=session_id,
            workspace_id=workspace_id,
            switches=switches,
            tokens=decision.classification.estimated_input_tokens,
            attempts=int(execution["attempts"]),
            retries=int(execution["retries"]),
            execution=execution,
        )
    else:
        if decision.selected_model:
            info = model_router.models_by_id.get(decision.selected_model)
            matched_score = next(
                (
                    score
                    for score in decision.eligible_models
                    if score.model_id == decision.selected_model
                ),
                None,
            )
            if info is not None and matched_score is not None:
                selected_candidate = Candidate(
                    provider=info.provider,
                    model=info.id,
                    reason=matched_score.explanation,
                    score=matched_score.total_score,
                )
        state.decisions.record(
            request_id=request_id,
            requested_model=context.preferred_model or "auto",
            classification=router_classification,
            candidates=candidates,
            selected=selected_candidate,
            reason=(
                selected_candidate.reason
                if selected_candidate is not None
                else decision.fallback_reason or "no eligible model"
            ),
            plain_reason=decision.explanation,
            dropped=dropped,
            session_id=session_id,
            workspace_id=workspace_id,
            tokens=decision.classification.estimated_input_tokens,
            attempts=0,
            retries=0,
        )
    payload_out = decision.as_dict()
    payload_out["request_id"] = request_id
    if execute:
        payload_out["execution"] = execution
    return payload_out


def _optimizer_router_classification(classification: TaskClassification) -> Classification:
    try:
        task_type = TaskType(classification.task_type)
    except ValueError:
        task_type = TaskType.OTHER
    return Classification(
        task_type=task_type,
        confidence=classification.confidence,
        reasons=classification.reasons,
    )


def _optimizer_chat_request(
    body: dict[str, Any],
    task_description: str,
    preferred_model: str | None,
) -> ChatRequest:
    raw_messages = body.get("messages")
    messages: list[ChatMessage] = []
    if isinstance(raw_messages, list):
        for item in raw_messages:
            if not isinstance(item, dict):
                continue
            content = item.get("content")
            messages.append(
                ChatMessage(
                    role=str(item.get("role") or "user"),
                    content=str(content) if content is not None else "",
                )
            )
    if not messages:
        messages = [ChatMessage(role="user", content=task_description)]
    max_tokens = _as_int(body.get("max_tokens"))
    return ChatRequest(
        model=preferred_model or "auto",
        messages=messages,
        tools=body.get("tools") or None,
        max_tokens=max_tokens if max_tokens > 0 else None,
        request_id=str(body.get("request_id") or "") or None,
    )


def _optimizer_execution_order(decision: Any) -> list[Any]:
    scores = list(decision.eligible_models)
    policy = decision.policy
    if policy == RoutingPolicy.LOW_LATENCY:
        scores.sort(key=lambda score: -score.components.latency_score)
    elif policy in {RoutingPolicy.COST_EFFICIENT, RoutingPolicy.BUDGET_RESTRICTED}:
        scores.sort(key=lambda score: (-score.components.cost_score, -score.total_score))
    elif policy == RoutingPolicy.CODING_SPECIALIST:
        scores.sort(
            key=lambda score: (
                -(score.components.tool_compatibility + score.components.expected_quality)
            )
        )
    else:
        scores.sort(key=lambda score: -score.total_score)
    selected = getattr(decision, "selected_model", None)
    if selected:
        scores.sort(key=lambda score: 0 if score.model_id == selected else 1)
    return scores


def _optimizer_execution_candidates(
    candidates: list[Candidate], policy: RoutingPolicy
) -> list[Candidate]:
    if policy == RoutingPolicy.MANUAL:
        return candidates[:1]
    return candidates


def _evaluation_workspace(state: GatewayState, session: Any) -> str | None:
    if session is not None and state.config.auth.enabled:
        return str(session.user.workspace_id)
    return None


def _evaluation_user(session: Any) -> str | None:
    return str(session.user.id) if session is not None else None


async def _start_optimizer_evaluation(
    state: GatewayState,
    body: dict[str, Any],
    *,
    workspace_id: str | None,
    user_id: str | None,
) -> dict[str, Any]:
    task_type_name = str(body.get("task_type") or EvalTaskType.CODE_GENERATION.value)
    try:
        task_type = EvalTaskType(task_type_name)
    except ValueError as exc:
        raise OpenAIHTTPError(
            400, f"invalid task_type: {task_type_name}", code="invalid_request"
        ) from exc
    live = bool(body.get("live", False))
    all_cases = [case for case in BenchmarkSuite.all_benchmarks() if case.task_type == task_type]
    if not all_cases:
        raise OpenAIHTTPError(
            400,
            f"no benchmark cases for task_type: {task_type_name}",
            code="no_benchmark_cases",
        )
    case_ids = body.get("case_ids")
    cases = [
        case
        for case in all_cases
        if not isinstance(case_ids, list) or case.task_id in {str(item) for item in case_ids}
    ]
    if not cases:
        raise OpenAIHTTPError(400, "no benchmark cases matched case_ids", code="invalid_request")
    available = {info.id: info for info in state.registry.models()}
    raw_model_ids = body.get("model_ids")
    if isinstance(raw_model_ids, list) and raw_model_ids:
        requested = [str(item) for item in raw_model_ids]
        unknown = [model_id for model_id in requested if model_id not in available]
        if unknown:
            raise OpenAIHTTPError(
                400,
                f"unknown model_ids: {', '.join(unknown)}",
                code="invalid_model",
            )
        selected_models = [available[model_id] for model_id in requested]
    else:
        selected_models = list(available.values())
    if not selected_models:
        raise OpenAIHTTPError(400, "no enabled models available for evaluation", code="no_models")
    model_payloads = [
        {
            "id": info.id,
            "provider": info.provider,
            "quality": info.quality,
            "latency_ms": info.latency_ms,
            "price_in": info.price_in,
            "price_out": info.price_out,
        }
        for info in selected_models
    ]
    credentials: dict[str, str] = {}
    if live:
        for provider_name in sorted({info.provider for info in selected_models}):
            provider_config = state.config.providers.get(provider_name)
            if provider_config is None or provider_config.kind == "mock":
                continue
            secret = state.secrets.get(provider_name, provider_config.api_key_env)
            if secret:
                credentials[provider_name] = secret
        if not credentials:
            raise OpenAIHTTPError(
                400,
                "live evaluation requires configured provider credentials",
                code="live_credentials_required",
            )
    model_records = [{"model_id": info.id, "provider": info.provider} for info in selected_models]
    eval_id = f"eval_{uuid.uuid4().hex[:16]}"
    state.evaluation_store.create(
        eval_id=eval_id,
        task_type=task_type.value,
        benchmark_version=BENCHMARK_VERSION,
        models=model_records,
        live=live,
        workspace_id=workspace_id,
        user_id=user_id,
        status="running",
    )
    try:
        engine = EvaluationEngine(
            models=model_payloads,
            provider_configs=dict(state.config.providers),
        )
        result = engine.evaluate(
            task_type=task_type,
            cases=cases,
            model_ids=[info.id for info in selected_models],
            live=live,
            credentials=credentials or None,
            eval_id=eval_id,
        )
        result_dicts = [item.as_dict() for item in result.results]
        record = state.evaluation_store.complete(
            eval_id,
            summary=result.summary,
            results=result_dicts,
        )
        if record is None:
            raise RuntimeError("evaluation record disappeared before completion")
    except Exception as exc:  # noqa: BLE001
        state.evaluation_store.fail(eval_id, f"{type(exc).__name__}: {exc}")
        state.logger.warning("optimizer_evaluation_failed", eval_id=eval_id, error=str(exc)[:200])
        raise OpenAIHTTPError(
            500,
            f"evaluation {eval_id} failed",
            error_type="server_error",
            code="evaluation_failed",
        ) from exc
    payload = record.as_dict()
    payload["results"] = result_dicts
    payload["created_at_eval"] = result.created_at
    return payload


@router.post("/v1/ops/optimizer/evaluate")
@router.post("/v1/ops/optimizer/evaluations")
async def optimizer_evaluate(request: Request) -> dict[str, Any]:
    """Start and persist an evaluation; mock by default, live with configured credentials."""
    _guard(request, csrf=True)
    state = _state(request)
    session = _session(state, request, required=False)
    if state.auth.has_users():
        _require_role(state, session, "developer")
    body = await _json_body(request)
    return await _start_optimizer_evaluation(
        state,
        body,
        workspace_id=_evaluation_workspace(state, session),
        user_id=_evaluation_user(session),
    )


@router.get("/v1/ops/optimizer/evaluations")
async def optimizer_evaluations(request: Request) -> dict[str, Any]:
    """List persisted evaluation runs with pagination and optional filters."""
    _guard(request)
    state = _state(request)
    session = _session(state, request, required=False)
    workspace_id = _evaluation_workspace(state, session)
    query = request.query_params
    limit = max(1, min(100, _as_int(query.get("limit")) or 20))
    offset = max(0, _as_int(query.get("offset")))
    status = str(query.get("status") or "").strip() or None
    if status is not None and status not in {"pending", "running", "completed", "failed"}:
        raise OpenAIHTTPError(400, f"invalid status: {status}", code="invalid_request")
    task_type = str(query.get("task_type") or "").strip() or None
    records, total = state.evaluation_store.list(
        workspace_id=workspace_id,
        status=status,
        task_type=task_type,
        limit=limit,
        offset=offset,
    )
    return {
        "evaluations": [record.as_dict() for record in records],
        "total": total,
        "limit": limit,
        "offset": offset,
        "has_more": offset + len(records) < total,
    }


@router.get("/v1/ops/optimizer/evaluations/{eval_id}")
async def optimizer_evaluation(request: Request, eval_id: str) -> dict[str, Any]:
    """Retrieve a persisted evaluation run."""
    _guard(request)
    state = _state(request)
    session = _session(state, request, required=False)
    record = state.evaluation_store.get(eval_id, workspace_id=_evaluation_workspace(state, session))
    if record is None:
        raise OpenAIHTTPError(404, f"evaluation not found: {eval_id}", code="not_found")
    return record.as_dict()


@router.get("/v1/ops/optimizer/evaluations/{eval_id}/results")
async def optimizer_evaluation_results(request: Request, eval_id: str) -> dict[str, Any]:
    """Retrieve paginated per-case results for an evaluation run."""
    _guard(request)
    state = _state(request)
    session = _session(state, request, required=False)
    workspace_id = _evaluation_workspace(state, session)
    record = state.evaluation_store.get(eval_id, workspace_id=workspace_id)
    if record is None:
        raise OpenAIHTTPError(404, f"evaluation not found: {eval_id}", code="not_found")
    query = request.query_params
    limit = max(1, min(500, _as_int(query.get("limit")) or 100))
    offset = max(0, _as_int(query.get("offset")))
    page = state.evaluation_store.results(
        eval_id,
        workspace_id=workspace_id,
        limit=limit,
        offset=offset,
    )
    if page is None:
        raise OpenAIHTTPError(404, f"evaluation not found: {eval_id}", code="not_found")
    results, total = page
    return {
        "eval_id": record.eval_id,
        "task_type": record.task_type,
        "benchmark_version": record.benchmark_version,
        "status": record.status,
        "summary": record.summary,
        "error": record.error,
        "results": results,
        "total": total,
        "limit": limit,
        "offset": offset,
        "has_more": offset + len(results) < total,
    }


@router.post("/v1/ops/providers/{name}/models/{model:path}/preference")
async def provider_model_preference(request: Request, name: str, model: str) -> dict[str, Any]:
    """Set enabled/preferred/manual flags for a model in the local catalog."""
    _guard(request, csrf=True)
    state = _state(request)
    session = _session(state, request, required=False)
    if state.auth.has_users():
        _require_role(state, session, "admin")
    config = state.config.providers.get(name)
    if config is None:
        raise OpenAIHTTPError(404, f"unknown provider: {name}", code="not_found")
    provider = state.registry.get(name) if config.enabled else None
    if provider is None:
        raise OpenAIHTTPError(409, f"provider is disabled: {name}", code="provider_disabled")
    body = await _json_body(request)

    def flag(field: str) -> bool | None:
        value = body.get(field)
        if value is None:
            raw = request.query_params.get(field)
            if raw is not None:
                value = raw.lower() in {"1", "true", "yes", "on"}
        return bool(value) if value is not None else None

    enabled = flag("enabled")
    preferred = flag("preferred")
    manual = flag("manual")
    if enabled is None and preferred is None and manual is None:
        raise OpenAIHTTPError(
            400,
            "at least one of enabled, preferred, manual must be provided",
            code="invalid_request",
        )
    model_id = model if model.startswith(f"{name}/") else f"{name}/{model}"
    result = state.catalog.set_preference(
        model_id,
        enabled=enabled,
        preferred=preferred,
        manual=manual,
    )
    return {"provider": name, "model": model_id, **result}


@router.post("/v1/chat/completions", response_model=None)
async def chat_completions(
    http_request: Request, payload: ChatRequest
) -> StreamingResponse | JSONResponse:
    state = _state(http_request)
    request_id = _request_id(http_request)
    logger = state.logger.child(request_id)
    logger.info(
        "chat_request",
        model=payload.model,
        messages=len(payload.messages),
        tools=len(payload.tools or []),
        stream=payload.stream,
    )
    session_id = (
        str((payload.ops or {}).get("session_id"))
        if (payload.ops or {}).get("session_id")
        else None
    )
    session = _session(state, http_request, required=False)
    auth_required = (
        state.config.auth.enabled
        and state.config.auth.require_session_for_chat
        and state.auth.has_users()
    )
    if auth_required and session is None:
        raise OpenAIHTTPError(
            401,
            "local sign-in required",
            error_type="authentication_error",
            code="unauthorized",
        )
    classification = classify_task(payload, config=state.config.router)
    est_tokens = _estimate_tokens(payload)
    workspace_id = session.user.workspace_id if session else None
    _apply_studio_controls(state, payload, session_id, workspace_id)
    kept, dropped = filter_candidates(
        payload,
        state.registry,
        state.catalog,
        state.tracker,
        state.config,
        est_tokens=est_tokens,
    )
    if not kept:
        detail = ", ".join(item.reason for item in dropped[:3]) or "unknown constraint"
        state.decisions.record(
            request_id=request_id,
            requested_model=payload.model,
            classification=classification,
            candidates=[],
            selected=None,
            reason=detail,
            dropped=dropped,
            session_id=session_id,
            workspace_id=workspace_id,
        )
        logger.warning("routing_failed", model=payload.model, reason=detail)
        raise OpenAIHTTPError(
            400,
            f"no enabled model can serve '{payload.model}' under current constraints: {detail}",
            error_type="invalid_request_error",
            code="no_available_model",
        )
    candidates = score_candidates(
        kept,
        payload,
        state.tracker,
        state.config,
        task=classification,
        priors=state.priors,
        bandit=state.bandit,
        predictor=state.success_predictor,
        est_tokens=est_tokens,
    )
    cascade = (
        plan_cascade(
            classification.task_type,
            candidates,
            state.config.router,
            allow_paid=bool((payload.ops or {}).get("allow_paid")),
        )
        if state.config.router.cascade_enabled
        else None
    )
    ordered = list(cascade.candidates) if cascade else candidates
    if not ordered:
        ordered = candidates
    cascade_levels = [step.level.value for step in cascade.steps] if cascade else []

    if payload.stream:
        candidate, first, stream, switches, admitted, attempts = await _prepare_stream(
            state, payload, ordered, logger
        )
        reason = _reason(candidate, switches)
        state.decisions.record(
            request_id=request_id,
            requested_model=payload.model,
            classification=classification,
            candidates=candidates,
            selected=candidate,
            reason=reason,
            plain_reason=f"Chose {candidate.model}: {reason}",
            dropped=dropped,
            cascade=cascade_levels,
            prediction=candidate.fit,
            session_id=session_id,
            workspace_id=workspace_id,
            switches=switches,
            tokens=est_tokens,
            attempts=attempts,
            retries=max(0, attempts - 1),
        )
        response_headers = _headers(candidate, reason, request_id, classification.task_type.value)
        response_headers.update(
            {
                "Content-Type": "text/event-stream",
                "Cache-Control": "no-cache",
                "X-Accel-Buffering": "no",
            }
        )

        async def body() -> AsyncIterator[bytes]:
            yield _sse(_chunk_payload(first, payload.model, candidate, reason, switches, attempts))
            try:
                async for chunk in stream:
                    yield _sse(
                        _chunk_payload(chunk, payload.model, candidate, reason, switches, attempts)
                    )
            except ProviderError as exc:
                logger.error("stream_failed_after_start", provider=exc.provider, kind=exc.kind)
                yield _sse(
                    {
                        "id": f"chatcmpl-{request_id}",
                        "object": "chat.completion.chunk",
                        "created": int(time.time()),
                        "model": payload.model,
                        "choices": [{"index": 0, "delta": {}, "finish_reason": "error"}],
                        "error": {
                            "message": "upstream stream failed",
                            "type": "server_error",
                            "param": None,
                            "code": exc.kind,
                        },
                    }
                )
            finally:
                await stream.aclose()
                if admitted:
                    state.tracker.release(candidate.provider, candidate.model)
            yield _sse("[DONE]")

        return StreamingResponse(body(), headers=response_headers, status_code=200)

    try:
        candidate, response, verification, switches = await _complete_cascade(
            state, payload, ordered, classification, logger, workspace_id
        )
    except ProviderError as exc:
        state.decisions.record(
            request_id=request_id,
            requested_model=payload.model,
            classification=classification,
            candidates=candidates,
            selected=None,
            reason=exc.message,
            dropped=dropped,
            cascade=cascade_levels,
            session_id=session_id,
            workspace_id=workspace_id,
            tokens=est_tokens,
        )
        raise
    reason = response.reason
    state.decisions.record(
        request_id=request_id,
        requested_model=payload.model,
        classification=classification,
        candidates=candidates,
        selected=candidate,
        reason=reason,
        plain_reason=(
            f"Chose {candidate.model} because: {candidate.reason}; "
            f"{len(dropped)} model(s) dropped by hard constraints."
        ),
        dropped=dropped,
        cascade=cascade_levels,
        verification=verification,
        bandit={
            "selected_mean": state.bandit.mean(classification.task_type.value, candidate.model)
        },
        prediction=candidate.fit,
        session_id=session_id,
        workspace_id=workspace_id,
        switches=switches,
        tokens=est_tokens,
        attempts=response.attempts,
        retries=response.retries,
    )
    response_headers = _headers(candidate, reason, request_id, classification.task_type.value)
    return JSONResponse(
        _response_payload(payload, response, verification),
        headers=response_headers,
        status_code=200,
    )


@router.post("/v1/ops/upload")
@router.post("/ops/files/upload")
async def upload_files(request: Request, payload: UploadRequest) -> dict[str, Any]:
    _guard(request, csrf=True)
    state = _state(request)
    session = _session(state, request, required=False)
    try:
        items = payload.as_items()
    except ValueError as exc:
        raise OpenAIHTTPError(400, str(exc), code="invalid_upload") from exc
    workspace_id = session.user.workspace_id if session and state.config.auth.enabled else None
    user_id = session.user.id if session and state.config.auth.enabled else None
    try:
        manifest = state.uploads.extract(
            items,
            session_id=payload.session_id,
            workspace_id=workspace_id,
            user_id=user_id,
        )
    except ValueError:
        raise OpenAIHTTPError(404, "upload session not found", code="not_found") from None
    return manifest.as_dict()


@router.get("/v1/ops/files")
async def list_upload_sessions(request: Request) -> dict[str, Any]:
    state = _state(request)
    session = _session(state, request, required=False)
    _guard(request)
    workspace_id = session.user.workspace_id if session and state.config.auth.enabled else None
    return {"sessions": state.uploads.list_sessions(workspace_id=workspace_id)}


@router.get("/v1/ops/files/{session_id}")
async def explain_upload_session(request: Request, session_id: str) -> dict[str, Any]:
    state = _state(request)
    session = _session(state, request, required=False)
    _guard(request)
    workspace_id = session.user.workspace_id if session and state.config.auth.enabled else None
    manifest = state.uploads.explain(session_id, workspace_id=workspace_id)
    if manifest is None:
        raise OpenAIHTTPError(404, f"upload session not found: {session_id}", code="not_found")
    return manifest.as_dict()


@router.delete("/v1/ops/files/{session_id}")
async def delete_upload_session(request: Request, session_id: str) -> dict[str, Any]:
    state = _state(request)
    session = _session(state, request, required=False)
    _guard(request, csrf=True)
    workspace_id = session.user.workspace_id if session and state.config.auth.enabled else None
    deleted = state.uploads.delete_session(session_id, workspace_id=workspace_id)
    if not deleted:
        raise OpenAIHTTPError(404, f"upload session not found: {session_id}", code="not_found")
    return {"session_id": session_id, "deleted": True}


@router.post("/v1/ops/context")
async def build_context(request: Request, payload: dict[str, Any]) -> dict[str, Any]:
    _guard(request, csrf=True)
    state = _state(request)
    session = _session(state, request, required=False)
    workspace_id = session.user.workspace_id if session and state.config.auth.enabled else None
    task = str(payload.get("task", "")).strip()
    if not task:
        raise OpenAIHTTPError(400, "task is required", code="invalid_context_request")
    try:
        root = state.tasks.resolve_project_root(
            str(payload.get("project_root", ".")), workspace_id=workspace_id
        )
        workspace_scope = workspace_id or state.auth.default_workspace_id()
        scope = index_scope(workspace_scope, root)
        if state.config.index.enabled:
            profile = state.tasks._profile(root)
            paths = discover_index_paths(root, profile.index.exclude_globs)
            state.index.index(
                root,
                paths,
                exclude_globs=profile.index.exclude_globs,
                scope=scope,
            )
        budget = payload.get("token_budget")
        context = state.context.build(
            task,
            step_type=payload.get("step_type"),
            project_summary=payload.get("project_summary"),
            plan_summary=payload.get("plan_summary"),
            tool_outputs=payload.get("tool_outputs") or [],
            pinned=payload.get("pinned") or [],
            token_budget=int(budget) if budget is not None else None,
            project_root=str(root),
            workspace_id=workspace_scope,
            user_id=session.user.id if session else "local",
        )
    except (ValueError, OSError) as exc:
        raise OpenAIHTTPError(400, str(exc), code="invalid_context_request") from exc
    return context.as_dict() | {"project_root": str(root)}


@router.post("/v1/ops/tasks")
async def create_task(request: Request, payload: TaskCreate) -> dict[str, Any]:
    _guard(request, csrf=True)
    state = _state(request)
    session = _session(state, request, required=False)
    try:
        task = state.tasks.submit(
            payload,
            user_id=session.user.id if session else None,
            workspace_id=session.user.workspace_id if session else None,
        )
    except (ValueError, OSError) as exc:
        raise OpenAIHTTPError(400, str(exc), code="invalid_task") from exc
    return task.as_dict()


@router.get("/v1/ops/tasks")
async def list_tasks(request: Request) -> dict[str, Any]:
    state = _state(request)
    session = _session(state, request, required=False)
    _guard(request)
    limit = _as_int(request.query_params.get("limit")) or 20
    workspace_id = session.user.workspace_id if session and state.config.auth.enabled else None
    tasks = state.tasks.list_tasks(limit=max(1, min(200, limit)), workspace_id=workspace_id)
    return {"tasks": [task.as_dict() for task in tasks]}


@router.get("/v1/ops/tasks/{task_id}")
async def get_task(request: Request, task_id: str) -> dict[str, Any]:
    state = _state(request)
    session = _session(state, request, required=False)
    _guard(request)
    workspace_id = session.user.workspace_id if session and state.config.auth.enabled else None
    try:
        return state.tasks.get(task_id, workspace_id=workspace_id).as_dict()
    except KeyError as exc:
        raise OpenAIHTTPError(404, str(exc), code="not_found") from exc


@router.post("/v1/ops/demo/run")
async def run_demo(request: Request, payload: dict[str, Any] | None = None) -> dict[str, Any]:
    from ops.agents.demo import run_forced_limit_demo

    _guard(request, csrf=True)
    state = _state(request)
    session = _session(state, request, required=False)
    workspace_id = session.user.workspace_id if session and state.config.auth.enabled else None
    body = payload or {}
    try:
        root = state.tasks.resolve_project_root(
            str(body.get("project_root", ".")), workspace_id=workspace_id
        )
    except ValueError as exc:
        raise OpenAIHTTPError(400, str(exc), code="invalid_project_root") from exc
    session_id = str(body.get("session_id") or "").strip() or f"demo-{uuid.uuid4().hex[:8]}"
    return await run_forced_limit_demo(state.config, project_root=root, session_id=session_id)


@router.post("/v1/ops/agents/run")
async def run_agents(request: Request, payload: dict[str, Any]) -> dict[str, Any]:
    _guard(request, csrf=True)
    state = _state(request)
    session = _session(state, request, required=False)
    workspace_id = session.user.workspace_id if session and state.config.auth.enabled else None
    task = str(payload.get("task", "")).strip()
    if not task:
        raise OpenAIHTTPError(400, "task is required", code="invalid_agent_run")
    try:
        root = state.tasks.resolve_project_root(
            str(payload.get("project_root", ".")),
            workspace_id=workspace_id,
        )
    except ValueError as exc:
        raise OpenAIHTTPError(400, str(exc), code="invalid_project_root") from exc
    session_id = str(payload.get("session_id") or "").strip() or None
    raw_mode = str(payload.get("mode") or "build").strip().lower()
    if raw_mode not in {"plan", "build"}:
        raise OpenAIHTTPError(400, f"invalid mode: {raw_mode}", code="invalid_mode")
    try:
        policy = (
            policy_from_rules(payload.get("permission_rules"))
            if payload.get("permission_rules") is not None
            else None
        )
    except ValueError as exc:
        raise OpenAIHTTPError(400, str(exc), code="invalid_permission_rules") from exc
    orchestrator = state.build_orchestrator(
        with_verifier=bool(payload.get("verify", False)),
        workspace_id=workspace_id,
        user_id=session.user.id if session else None,
        mode=raw_mode,
        policy=policy,
    )
    task_id = str(payload.get("task_id") or "").strip() or None
    run = await orchestrator.run(
        task,
        project_root=root,
        session_id=session_id,
        task_id=task_id,
        user_id=session.user.id if session else None,
        workspace_id=workspace_id,
    )
    state.agent_runs[agent_run_key(workspace_id, run.session_id)] = orchestrator
    return run.as_dict()


@router.post("/v1/ops/agents/{session_id}/resume")
async def resume_agents(request: Request, session_id: str) -> dict[str, Any]:
    _guard(request, csrf=True)
    state = _state(request)
    session = _session(state, request, required=False)
    workspace_id = session.user.workspace_id if session and state.config.auth.enabled else None
    if state.checkpoints.latest(session_id, workspace_id=workspace_id) is None:
        raise OpenAIHTTPError(404, "agent run not found", code="not_found")
    run_key = agent_run_key(workspace_id, session_id)
    orchestrator = state.agent_runs.get(run_key) or state.build_orchestrator(
        with_verifier=False,
        workspace_id=workspace_id,
        user_id=session.user.id if session else None,
    )
    try:
        run = await orchestrator.resume(
            session_id,
            user_id=session.user.id if session else None,
            workspace_id=workspace_id,
        )
    except (KeyError, ValueError) as exc:
        raise OpenAIHTTPError(404, str(exc), code="no_checkpoint") from exc
    state.agent_runs[run_key] = orchestrator
    return run.as_dict()


@router.post("/v1/ops/agents/{session_id}/cancel")
async def cancel_agents(request: Request, session_id: str) -> dict[str, Any]:
    state = _state(request)
    session = _session(state, request, required=False)
    _guard(request, csrf=True)
    workspace_id = session.user.workspace_id if session and state.config.auth.enabled else None
    if state.checkpoints.latest(session_id, workspace_id=workspace_id) is None:
        raise OpenAIHTTPError(404, "agent run not found", code="not_found")
    orchestrator = state.agent_runs.get(agent_run_key(workspace_id, session_id))
    if orchestrator is None:
        raise OpenAIHTTPError(404, "agent run not found", code="not_found")
    orchestrator.cancel()
    return {"session_id": session_id, "cancelled": True}


@router.get("/v1/ops/agents/{session_id}/events")
async def agent_events(request: Request, session_id: str) -> dict[str, Any]:
    state = _state(request)
    session = _session(state, request, required=False)
    _guard(request)
    workspace_id = session.user.workspace_id if session and state.config.auth.enabled else None
    checkpoint = state.checkpoints.latest(session_id, workspace_id=workspace_id)
    events = state.agent_events.list(session_id=session_id, workspace_id=workspace_id, limit=500)
    if not events:
        orchestrator = state.agent_runs.get(agent_run_key(workspace_id, session_id))
        events = orchestrator.events.history(session_id=session_id) if orchestrator else []
    if not events and checkpoint is None:
        return {"session_id": session_id, "events": []}
    return {"session_id": session_id, "events": events}


@router.get("/v1/ops/checkpoints/{session_id}")
async def list_checkpoints(request: Request, session_id: str) -> dict[str, Any]:
    state = _state(request)
    session = _session(state, request, required=False)
    _guard(request)
    workspace_id = session.user.workspace_id if session and state.config.auth.enabled else None
    checkpoints = state.checkpoints.list(session_id, workspace_id=workspace_id)
    return {
        "session_id": session_id,
        "checkpoints": [checkpoint.as_dict() for checkpoint in checkpoints],
    }


@router.get("/v1/ops/approvals")
async def list_approvals(request: Request) -> dict[str, Any]:
    _guard(request)
    state = _state(request)
    session = _session(state, request, required=False)
    workspace_id = session.user.workspace_id if session and state.config.auth.enabled else None
    session_id = str(request.query_params.get("session_id") or "").strip() or None
    state_filter = str(request.query_params.get("state") or "").strip() or None
    records = state.approvals.list(
        session_id,
        state=state_filter,
        workspace_id=workspace_id,
        limit=200,
    )
    return {"approvals": [record.as_dict() for record in records]}


@router.get("/v1/ops/approvals/{approval_id}")
async def get_approval(request: Request, approval_id: str) -> dict[str, Any]:
    _guard(request)
    state = _state(request)
    session = _session(state, request, required=False)
    workspace_id = session.user.workspace_id if session and state.config.auth.enabled else None
    record = state.approvals.get(approval_id, workspace_id=workspace_id)
    if record is None:
        raise OpenAIHTTPError(404, "approval not found", code="not_found")
    return record.as_dict()


@router.post("/v1/ops/approvals/{approval_id}/decision")
async def decide_approval(
    request: Request, approval_id: str, payload: dict[str, Any]
) -> dict[str, Any]:
    _guard(request, csrf=True)
    state = _state(request)
    session = _session(state, request, required=False)
    if state.auth.has_users():
        _require_role(state, session, "developer")
    workspace_id = session.user.workspace_id if session and state.config.auth.enabled else None
    decision = str(payload.get("decision") or "").strip()
    note = str(payload.get("note") or "")
    try:
        record = state.approvals.decide(
            approval_id,
            decision,
            actor=session.user.email if session else "local",
            note=note,
            workspace_id=workspace_id,
        )
    except ApprovalNotFound as exc:
        raise OpenAIHTTPError(404, str(exc), code="not_found") from exc
    except ApprovalConflict as exc:
        raise OpenAIHTTPError(409, str(exc), code="approval_conflict") from exc
    except ApprovalError as exc:
        raise OpenAIHTTPError(422, str(exc), code="invalid_decision") from exc
    return {
        **record.as_dict(),
        "resume_required": record.state in {"approved", "rejected"},
    }


@router.post("/v1/ops/approvals/{approval_id}/files")
async def decide_approval_file(
    request: Request, approval_id: str, payload: dict[str, Any]
) -> dict[str, Any]:
    _guard(request, csrf=True)
    state = _state(request)
    session = _session(state, request, required=False)
    if state.auth.has_users():
        _require_role(state, session, "developer")
    workspace_id = session.user.workspace_id if session and state.config.auth.enabled else None
    path = str(payload.get("path") or "").strip()
    decision = str(payload.get("decision") or "").strip()
    note = str(payload.get("note") or "")
    try:
        record = state.approvals.decide_file(
            approval_id,
            path,
            decision,
            actor=session.user.email if session else "local",
            note=note,
            workspace_id=workspace_id,
        )
    except ApprovalNotFound as exc:
        raise OpenAIHTTPError(404, str(exc), code="not_found") from exc
    except ApprovalConflict as exc:
        raise OpenAIHTTPError(409, str(exc), code="approval_conflict") from exc
    except ApprovalError as exc:
        raise OpenAIHTTPError(422, str(exc), code="invalid_file_decision") from exc
    return record.as_dict()


@router.get("/v1/ops/memory/{session_id}")
async def show_memory(request: Request, session_id: str) -> dict[str, Any]:
    state = _state(request)
    session = _session(state, request, required=False)
    _guard(request)
    workspace_id = session.user.workspace_id if session and state.config.auth.enabled else None
    if state.checkpoints.latest(session_id, workspace_id=workspace_id) is None:
        return {"session_id": session_id, "files": {}}
    return {
        "session_id": session_id,
        "files": state.memory_store.show(session_id, workspace_id=workspace_id),
    }


@router.post("/v1/ops/research")
async def research_docs(request: Request, payload: dict[str, Any]) -> dict[str, Any]:
    _guard(request, csrf=True)
    state = _state(request)
    query = str(payload.get("query", "")).strip()
    url = str(payload.get("url", "")).strip()
    if not query or not url:
        raise OpenAIHTTPError(400, "query and url are required", code="invalid_research_request")
    return state.researcher.research(query=query, url=url).as_dict()


_HUB_STALE_THRESHOLDS: dict[str, int] = {
    "limit": 14,
    "price": 7,
    "news": 30,
    "benchmark": 90,
    "model": 90,
}


def _hub_json(raw: Any, default: Any) -> Any:
    if raw is None:
        return default
    if not isinstance(raw, str):
        return raw
    try:
        return json.loads(raw)
    except ValueError:
        return default


def _hub_page_args(limit: int, offset: int) -> tuple[int, int]:
    return max(1, min(200, int(limit))), max(0, int(offset))


@router.get("/v1/ops/hub/sources")
async def hub_sources(request: Request, limit: int = 50, offset: int = 0) -> dict[str, Any]:
    _guard(request)
    state = _state(request)
    page_limit, page_offset = _hub_page_args(limit, offset)
    items, total = state.data_hub.list_sources(limit=page_limit, offset=page_offset)
    return {
        "scope": "global_catalog",
        "items": items,
        "total": total,
        "limit": page_limit,
        "offset": page_offset,
    }


@router.get("/v1/ops/hub/stale")
async def hub_stale(request: Request, limit: int = 50, offset: int = 0) -> dict[str, Any]:
    _guard(request)
    state = _state(request)
    page_limit, page_offset = _hub_page_args(limit, offset)
    today = datetime.now(UTC).date().isoformat()
    raw_items = state.data_hub.stale(_HUB_STALE_THRESHOLDS, today=today)
    raw_items.sort(key=lambda item: (-int(item.get("age_days", 0)), str(item.get("subject", ""))))
    total = len(raw_items)
    sliced = raw_items[page_offset : page_offset + page_limit]
    items = [
        {
            "kind": str(row.get("kind") or ""),
            "subject": str(row.get("subject") or ""),
            "key": str(row.get("key") or ""),
            "observed_at": row.get("observed_at"),
            "valid_from": row.get("valid_from"),
            "age_days": int(row.get("age_days") or 0),
            "threshold_days": _HUB_STALE_THRESHOLDS.get(str(row.get("kind") or ""), 30),
            "provenance": (
                prov if isinstance((prov := _hub_json(row.get("provenance"), {})), dict) else {}
            ),
        }
        for row in sliced
    ]
    return {
        "scope": "global_catalog",
        "as_of": today,
        "thresholds": dict(_HUB_STALE_THRESHOLDS),
        "items": items,
        "total": total,
        "limit": page_limit,
        "offset": page_offset,
    }


@router.get("/v1/ops/hub/provenance/{model:path}")
async def hub_provenance(
    request: Request, model: str, limit: int = 50, offset: int = 0
) -> dict[str, Any]:
    _guard(request)
    state = _state(request)
    cleaned = model.strip()
    if not cleaned:
        raise OpenAIHTTPError(400, "model is required", code="invalid_model")
    page_limit, page_offset = _hub_page_args(limit, offset)
    rows = state.data_hub.provenance(cleaned)
    if not rows:
        raise OpenAIHTTPError(
            404, f"no provenance records found for model: {cleaned}", code="not_found"
        )
    total = len(rows)
    sliced = rows[page_offset : page_offset + page_limit]
    items = [
        {
            "kind": str(row.get("kind") or ""),
            "subject": str(row.get("subject") or ""),
            "key": str(row.get("key") or ""),
            "value": _hub_json(row.get("value"), row.get("value")),
            "unit": row.get("unit"),
            "valid_from": row.get("valid_from"),
            "observed_at": row.get("observed_at"),
            "quality": float(row.get("quality") or 0.0),
            "provenance": (
                prov if isinstance((prov := _hub_json(row.get("provenance"), {})), dict) else {}
            ),
        }
        for row in sliced
    ]
    return {
        "scope": "global_catalog",
        "model": cleaned,
        "items": items,
        "total": total,
        "limit": page_limit,
        "offset": page_offset,
    }


@router.get("/v1/ops/hub/runs")
async def hub_runs(request: Request, limit: int = 50, offset: int = 0) -> dict[str, Any]:
    _guard(request)
    state = _state(request)
    page_limit, page_offset = _hub_page_args(limit, offset)
    items, total = state.data_hub.list_runs(limit=page_limit, offset=page_offset)
    return {
        "scope": "global_catalog",
        "items": items,
        "total": total,
        "limit": page_limit,
        "offset": page_offset,
    }


@router.post("/v1/ops/plan")
async def ops_plan(request: Request, payload: dict[str, Any]) -> dict[str, Any]:
    _guard(request, csrf=True)
    state = _state(request)
    session = _session(state, request, required=False)
    workspace_id = session.user.workspace_id if session and state.config.auth.enabled else None
    task = str(payload.get("task", "")).strip()
    if not task:
        raise OpenAIHTTPError(400, "task is required", code="invalid_plan_request")
    now = float(payload.get("now") or time.time())
    deadline_raw = payload.get("deadline")
    if deadline_raw is None:
        raise OpenAIHTTPError(400, "deadline is required", code="invalid_deadline")
    try:
        deadline = deadline_epoch(deadline_raw, now=now)
    except (ValueError, TypeError) as exc:
        raise OpenAIHTTPError(400, str(exc), code="invalid_deadline") from exc
    settings = state.config.planner
    steps = estimate_steps(
        task,
        task_type=str(payload["task_type"]) if payload.get("task_type") else None,
        files=_files_for_plan(state, payload, workspace_id=workspace_id),
        max_steps=settings.max_steps,
        safety_multiplier=settings.safety_multiplier,
        tokens_per_file_kib=settings.tokens_per_file_kib,
        base_step_seconds=settings.base_step_seconds,
        seconds_per_1k_tokens=settings.seconds_per_1k_tokens,
        p90_spread=settings.p90_spread,
    )
    plan = plan_schedule(
        task,
        steps,
        _capacities(state, now=now),
        now=now,
        deadline=deadline,
        policy=_plan_policy(state, payload),
    )
    return plan.as_dict()


@router.get("/v1/ops/forecast")
async def ops_forecast(request: Request) -> dict[str, Any]:
    state = _state(request)
    _guard(request)
    query = request.query_params
    provider_filter = query.get("provider")
    model_filter = query.get("model")
    now = float(query.get("now") or time.time())
    horizon = state.config.forecast.horizon_hours * 3600.0
    forecasts: list[dict[str, Any]] = []
    for rule in state.limits.all():
        if provider_filter and rule.provider != provider_filter:
            continue
        if model_filter and rule.model not in {model_filter, "*"}:
            continue
        events = state.quota_store.events_since(
            rule.provider, rule.model, now - max(horizon, 86400.0)
        )
        samples = [
            UsageSample(float(item["occurred_at"]), _as_int(item.get("request_count")))
            for item in events
        ]
        settings = state.config.forecast
        for item in forecast_exhaustion(
            rule.provider,
            rule.model,
            state.tracker,
            rule,
            now=datetime.fromtimestamp(now, tz=UTC),
            samples=samples,
            alpha=settings.alpha,
            min_samples=settings.min_samples,
            prior_rate_per_hour=settings.prior_rate_per_hour,
            p90_rate_factor=settings.p90_rate_factor,
        ):
            forecasts.append(item.as_dict())
    return {"forecasts": forecasts, "now": now, "is_estimate": True}


@router.get("/v1/ops/gate")
async def ops_gate_status(request: Request) -> dict[str, Any]:
    _guard(request)
    state = _state(request)
    session = _session(state, request, required=False)
    workspace_id = session.user.workspace_id if session and state.config.auth.enabled else None
    return state.cost_gate.snapshot(workspace_id=workspace_id)


@router.post("/v1/ops/gate/consent")
async def ops_gate_consent(request: Request, payload: dict[str, Any]) -> dict[str, Any]:
    _guard(request, csrf=True)
    state = _state(request)
    session = _session(state, request, required=False)
    workspace_id = session.user.workspace_id if session and state.config.auth.enabled else None
    session_id = str(payload.get("session_id") or "").strip()
    if not session_id:
        raise OpenAIHTTPError(400, "session_id is required", code="invalid_consent")
    gate = state.cost_gate
    try:
        consent = gate.grant_consent(
            studio_consent_key(workspace_id, session_id),
            ttl_seconds=payload.get("ttl_seconds"),
            cap_usd=payload.get("cap_usd"),
        )
    except GateError as exc:
        raise OpenAIHTTPError(400, str(exc), code="consent_refused") from exc
    payload_out = consent.as_dict()
    payload_out["session_id"] = session_id
    return payload_out


@router.post("/v1/ops/gate/estimate")
async def ops_gate_estimate(request: Request, payload: dict[str, Any]) -> dict[str, Any]:
    _guard(request, csrf=True)
    state = _state(request)
    session = _session(state, request, required=False)
    workspace_id = session.user.workspace_id if session and state.config.auth.enabled else None
    model_id = str(payload.get("model") or "")
    info = state.catalog.get(model_id) or state.registry.find_model(model_id)
    if info is None:
        raise OpenAIHTTPError(404, f"model not found: {model_id}", code="not_found")
    gate = state.cost_gate
    estimate: CostEstimate = gate.estimate(
        info.provider,
        model_id,
        prompt_tokens=_as_int(payload.get("prompt_tokens")),
        completion_tokens=_as_int(payload.get("completion_tokens")),
        price_in_usd_per_1k=info.price_in,
        price_out_usd_per_1k=info.price_out,
        free=bool(info.free),
    )
    session_id = payload.get("session_id")
    decision_session = studio_consent_key(workspace_id, str(session_id)) if session_id else None
    decision = gate.decide(estimate, session_id=decision_session)
    return {"estimate": estimate.as_dict(), "decision": decision.as_dict()}


@router.get("/v1/ops/private")
async def ops_private(request: Request) -> dict[str, Any]:
    state = _state(request)
    _guard(request)
    result: dict[str, Any] = state.privacy.as_dict()
    path = request.query_params.get("path")
    if path:
        from ops.gate.privacy import classify_path

        result["path"] = classify_path(
            path,
            patterns=state.privacy.private_patterns,
        ).as_dict()
    return result


@router.get("/v1/ops/savings")
async def ops_savings(request: Request) -> dict[str, Any]:
    _guard(request)
    state = _state(request)
    session = _session(state, request, required=False)
    workspace_id = session.user.workspace_id if session and state.config.auth.enabled else None
    days = _as_int(request.query_params.get("days")) or state.config.report.default_days
    limit = _as_int(request.query_params.get("limit")) or 1000
    settings = state.config.report
    report = build_savings_report(
        state.decisions.all(limit=max(1, limit), workspace_id=workspace_id),
        state.catalog,
        days=days,
        baseline_model=settings.baseline_model,
        baseline_price_in_usd_per_1k=settings.baseline_price_in_usd_per_1k,
        baseline_price_out_usd_per_1k=settings.baseline_price_out_usd_per_1k,
        seconds_saved_per_switch=settings.seconds_saved_per_switch,
    )
    return report.as_dict()


def _lab_models(state: GatewayState) -> dict[str, ModelInfo]:
    merged: dict[str, ModelInfo] = {}
    for info in state.catalog.list_models():
        merged[info.id] = info
    for info in state.registry.models():
        merged.setdefault(info.id, info)
    return merged


def _lab_blocked(info: ModelInfo, reason: str) -> dict[str, Any]:
    return {
        "provider": info.provider,
        "model": info.id,
        "status": "blocked",
        "reason": reason,
        "latency_ms": None,
        "prompt_tokens": 0,
        "completion_tokens": 0,
        "total_tokens": 0,
        "cost_usd": 0.0,
        "output_chars": 0,
        "output_sha256": None,
        "finish_reason": None,
        "error_kind": None,
        "measured": False,
        "is_estimate": False,
    }


async def _lab_compare_one(
    state: GatewayState,
    info: ModelInfo,
    task: str,
    *,
    max_tokens: int,
    enabled: set[str],
) -> dict[str, Any]:
    if info.provider not in enabled:
        return _lab_blocked(info, "provider disabled")
    provider_config = state.config.providers.get(info.provider)
    if info.provider not in state.config.providers or provider_config is None:
        return _lab_blocked(info, "provider disabled")
    if state.config.mode.free_only and not info.free:
        return _lab_blocked(info, "free_only excludes paid model")
    if state.config.mode.local_only and not _is_local(
        info.provider, provider_config.base_url or ""
    ):
        return _lab_blocked(info, "local_only excludes remote model")
    if not state.breaker.allow(info.provider, info.id):
        return _lab_blocked(info, "circuit_open")

    request = ChatRequest(
        model=info.id,
        messages=[ChatMessage(role="user", content=task)],
        max_tokens=max_tokens,
        temperature=0.0,
        ops={"source": "router_lab"},
    )
    started = time.perf_counter()
    try:
        provider = state.registry.get(info.provider)
        response = await provider.chat(request, info.id)
    except ProviderError as exc:
        elapsed_ms = (time.perf_counter() - started) * 1000.0
        if exc.retry_after:
            state.tracker.block(exc.provider, exc.model, exc.retry_after)
        if exc.kind in RETRYABLE:
            state.breaker.record_failure(info.provider, info.id)
        state.logger.warning(
            "router_lab_call_failed",
            provider=info.provider,
            model=info.id,
            kind=exc.kind,
        )
        return {
            "provider": info.provider,
            "model": info.id,
            "status": "failed",
            "reason": exc.public_message(),
            "latency_ms": round(elapsed_ms, 2),
            "prompt_tokens": 0,
            "completion_tokens": 0,
            "total_tokens": 0,
            "cost_usd": 0.0,
            "output_chars": 0,
            "output_sha256": None,
            "finish_reason": None,
            "error_kind": exc.kind,
            "measured": True,
            "is_estimate": False,
        }

    elapsed_ms = (time.perf_counter() - started) * 1000.0
    state.breaker.record_success(info.provider, info.id)
    state.tracker.record(
        info.provider,
        info.id,
        prompt_tokens=response.usage.prompt_tokens,
        completion_tokens=response.usage.completion_tokens,
        headers=_rate_limit_headers(response.rate_limit),
    )
    message = response.choices[0].message if response.choices else {}
    text = str(message.get("content") or "")
    cost_usd = 0.0
    if not info.free:
        cost_usd = (response.usage.prompt_tokens / 1000.0) * (info.price_in or 0.0) + (
            response.usage.completion_tokens / 1000.0
        ) * (info.price_out or 0.0)
    return {
        "provider": info.provider,
        "model": info.id,
        "status": "ok",
        "reason": "completed",
        "latency_ms": round(elapsed_ms, 2),
        "prompt_tokens": response.usage.prompt_tokens,
        "completion_tokens": response.usage.completion_tokens,
        "total_tokens": response.usage.total_tokens,
        "cost_usd": round(cost_usd, 6),
        "output_chars": len(text),
        "output_sha256": hashlib.sha256(text.encode("utf-8")).hexdigest()[:16] if text else None,
        "finish_reason": response.choices[0].finish_reason if response.choices else None,
        "error_kind": None,
        "measured": True,
        "is_estimate": False,
    }


@router.post("/v1/ops/studio/router/compare")
async def studio_router_compare(request: Request, payload: dict[str, Any]) -> dict[str, Any]:
    _guard(request, csrf=True)
    state = _state(request)
    session = _session(state, request, required=False)
    workspace_id = session.user.workspace_id if session and state.config.auth.enabled else None
    task = str(payload.get("task", "")).strip()
    if not task:
        raise OpenAIHTTPError(400, "task is required", code="invalid_compare_request")
    if len(task) > 2000:
        raise OpenAIHTTPError(
            400, "task is too long (max 2000 chars)", code="invalid_compare_request"
        )
    max_tokens = max(1, min(128, _as_int(payload.get("max_tokens")) or 32))
    models = _lab_models(state)
    enabled = set(state.registry.enabled())
    requested = payload.get("models")
    selected: list[ModelInfo] = []
    if requested is not None:
        if not isinstance(requested, list) or not requested:
            raise OpenAIHTTPError(
                400, "models must be a non-empty list", code="invalid_compare_request"
            )
        if len(requested) > state.config.router.lab_max_models:
            raise OpenAIHTTPError(
                400,
                f"models is limited to {state.config.router.lab_max_models} entries",
                code="invalid_compare_request",
            )
        seen: set[str] = set()
        for raw in requested:
            key = str(raw).strip()
            info = models.get(key)
            if info is None:
                matches = [item for mid, item in models.items() if mid.endswith(f"/{key}")]
                if len(matches) == 1:
                    info = matches[0]
            if info is None:
                raise OpenAIHTTPError(404, f"unknown model: {key}", code="not_found")
            if info.id in seen:
                continue
            seen.add(info.id)
            selected.append(info)
    else:
        selected = [
            item
            for item in sorted(models.values(), key=lambda value: (value.provider, value.id))
            if item.provider in enabled
        ][: state.config.router.lab_max_models]
    if not selected:
        raise OpenAIHTTPError(
            409, "no enabled models available for comparison", code="no_available_model"
        )
    results: list[dict[str, Any]] = []
    for info in selected:
        results.append(
            await _lab_compare_one(state, info, task, max_tokens=max_tokens, enabled=enabled)
        )
    session_id = payload.get("session_id")
    entry = {
        "comparison_id": f"lab-{uuid.uuid4().hex[:12]}",
        "at": datetime.now(UTC).isoformat(),
        "task_sha256": task_digest(task),
        "task_chars": len(task),
        "session_id": str(session_id) if session_id else None,
        "workspace_id": workspace_id,
        "mode": state.cost_gate.mode.value,
        "max_tokens": max_tokens,
        "results": results,
        "compared": sum(1 for item in results if item["status"] == "ok"),
        "measured": True,
        "is_estimate": False,
        "note": (
            "Latency and token counts are measured from this gateway run; "
            "cost uses configured model prices. Prompt text and completions are not stored."
        ),
    }
    state.router_lab.record(entry)
    return entry


@router.get("/v1/ops/studio/router/lab")
async def studio_router_lab(request: Request) -> dict[str, Any]:
    state = _state(request)
    session = _session(state, request)
    workspace_id = session.user.workspace_id if session else None
    limit = max(1, min(50, _as_int(request.query_params.get("limit")) or 10))
    return {
        "comparisons": state.router_lab.recent(limit=limit, workspace_id=workspace_id),
        "circuits": state.breaker.snapshot(),
        "measured": True,
        "is_estimate": False,
    }
