"""Studio auth, onboarding, dashboard, settings, reports, and live events."""

from __future__ import annotations

import asyncio
import json
import time
from datetime import UTC, datetime
from typing import Any, cast

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, ConfigDict, Field

from ops.analytics.export import build_analytics, build_export_preview
from ops.auth.service import (
    ROLE_RANK,
    ROLES,
    AuthError,
    AuthStore,
    Session,
    User,
)
from ops.gate.cost_gate import GateError, GateMode, ModeChangeError
from ops.gateway.errors import OpenAIHTTPError
from ops.gateway.security import is_loopback
from ops.gateway.state import (
    GatewayState,
    studio_consent_key,
    studio_control_key,
)
from ops.providers.base import ModelInfo, ProviderError
from ops.providers.capabilities import provider_capabilities
from ops.providers.urls import validate_base_url
from ops.quota.forecast import UsageSample, forecast_exhaustion
from ops.report.savings import build_savings_report
from ops.router.predict import SuccessRecord
from ops.secrets.store import SecretStoreError

router = APIRouter()

_ALLOWED_MODES = {mode.value for mode in GateMode}


class Credentials(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: str = Field(min_length=3, max_length=320)
    password: str = Field(min_length=1, max_length=512)


class EmailPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: str = Field(min_length=3, max_length=320)


class TokenPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    token: str = Field(min_length=16, max_length=512)


class ResetPayload(TokenPayload):
    password: str = Field(min_length=1, max_length=512)


class RolePayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    role: str


class InvitePayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: str = Field(min_length=3, max_length=320)
    password: str = Field(min_length=1, max_length=512)
    role: str = "viewer"


class DeleteAccountPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    password: str = Field(min_length=1, max_length=512)


def _state(request: Request) -> GatewayState:
    return cast(GatewayState, request.app.state.gateway)


def _user_dict(user: User) -> dict[str, Any]:
    return {
        "id": user.id,
        "email": user.email,
        "created_at": user.created_at,
        "is_admin": user.is_admin,
        "role": user.role,
        "workspace_id": user.workspace_id,
        "email_verified": user.email_verified,
    }


def _local_first_run(state: GatewayState, request: Request) -> bool:
    """Allow local, account-free access until the first account is created."""
    if not state.config.auth.enabled or state.auth.has_users():
        return False
    client = request.client
    return client is not None and is_loopback(client.host)


def _require_role(state: GatewayState, session: Session | None, minimum: str) -> None:
    if session is None:
        if state.config.auth.enabled and state.auth.has_users():
            raise OpenAIHTTPError(
                401,
                "local sign-in required",
                error_type="authentication_error",
                code="unauthorized",
            )
        return
    if ROLE_RANK.get(session.user.role, -1) < ROLE_RANK[minimum]:
        raise OpenAIHTTPError(
            403,
            f"{minimum} role required",
            error_type="permission_error",
            code="forbidden",
        )


def _token_response(state: GatewayState, token: str, expires_at: float) -> dict[str, Any]:
    payload: dict[str, Any] = {"sent": True, "expires_at": expires_at}
    if state.config.auth.local_token_delivery:
        payload["token"] = token
        payload["delivery"] = "local"
    return payload


def _auth_error(exc: AuthError) -> OpenAIHTTPError:
    error_type = (
        "authentication_error" if exc.status_code in {401, 403, 423} else "invalid_request_error"
    )
    return OpenAIHTTPError(exc.status_code, str(exc), error_type=error_type, code=exc.code)


def _session(
    state: GatewayState,
    request: Request,
    *,
    required: bool = True,
    allow_local: bool = True,
) -> Session | None:
    if not state.config.auth.enabled:
        return None
    token = request.cookies.get(state.config.auth.cookie_name)
    session = state.auth.resolve_session(token)
    if session is None and required and not (allow_local and _local_first_run(state, request)):
        raise OpenAIHTTPError(
            401,
            "local sign-in required",
            error_type="authentication_error",
            code="unauthorized",
        )
    return session


def _require_csrf(state: GatewayState, request: Request, session: Session | None) -> None:
    if not state.config.auth.enabled or session is None:
        return
    candidate = request.headers.get("x-ops-csrf")
    if not AuthStore.csrf_matches(session, candidate):
        raise OpenAIHTTPError(403, "invalid csrf token", code="csrf_failed")


def _cookie_response(
    state: GatewayState,
    payload: dict[str, Any],
    *,
    token: str,
    expires_at: float,
    status_code: int = 200,
) -> JSONResponse:
    response = JSONResponse(payload, status_code=status_code)
    config = state.config.auth
    secure_cookie = config.secure_cookies or not is_loopback(state.config.server.host)
    response.set_cookie(
        config.cookie_name,
        token,
        max_age=max(1, int(expires_at - time.time())),
        httponly=True,
        samesite="lax",
        secure=secure_cookie,
        path="/",
    )
    return response


def _grant_payload(grant: Any) -> dict[str, Any]:
    return {
        "csrf": grant.csrf,
        "expires_at": grant.expires_at,
        "user": _user_dict(grant.user),
    }


def _has_secret(state: GatewayState, name: str) -> bool:
    config = state.config.providers.get(name)
    if config is None:
        return False
    try:
        return state.secrets.has(name, config.api_key_env)
    except SecretStoreError:
        return False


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


def _as_float(value: object) -> float | None:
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


def _all_models(state: GatewayState) -> list[ModelInfo]:
    merged: dict[str, ModelInfo] = {}
    for model in state.catalog.list_models():
        merged[model.id] = model
    for model in state.registry.models():
        merged.setdefault(model.id, model)
    return sorted(merged.values(), key=lambda item: (item.provider, item.id))


def _key_required(config: Any) -> bool:
    if config.kind == "mock" or not config.api_key_env:
        return False
    base_url = (config.base_url or "").lower()
    return not base_url.startswith(("http://127.0.0.1", "http://localhost", "http://[::1]"))


def _provider_rows(state: GatewayState) -> list[dict[str, Any]]:
    health = state.registry.health()
    rows: list[dict[str, Any]] = []
    for name, config in sorted(state.config.providers.items()):
        models = config.models or [
            model.id for model in _all_models(state) if model.provider == name
        ]
        rows.append(
            {
                "id": name,
                "enabled": config.enabled,
                "kind": config.kind,
                "free": config.free,
                "base_url": config.base_url,
                "models": models,
                "key_present": _has_secret(state, name),
                "key_required": _key_required(config),
                "capabilities": provider_capabilities(config),
                "health": health.get(name) if config.enabled else None,
            }
        )
    return rows


def _quota_rows(state: GatewayState, *, now: float) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for rule in state.limits.all():
        remaining = state.tracker.remaining(rule.provider, rule.model, now=now)
        rows.append(
            {
                "provider": rule.provider,
                "model": rule.model,
                "available": bool(remaining.get("available")),
                "reason": remaining.get("reason"),
                "requests_used": _as_int(remaining.get("requests_used")),
                "requests_limit": _as_int(remaining.get("requests_limit")) or None,
                "tokens_used": _as_int(remaining.get("tokens_used")),
                "tokens_limit": _as_int(remaining.get("tokens_limit")) or None,
                "next_reset": remaining.get("next_reset"),
                "retry_at": remaining.get("retry_at"),
                "reset_rule": rule.reset_rule,
                "source_url": rule.source_url,
                "verified_on": rule.verified_on,
                "confidence": rule.confidence,
                "is_estimate": True,
            }
        )
    return rows


def _forecast_rows(state: GatewayState, *, now: float) -> list[dict[str, Any]]:
    horizon = state.config.forecast.horizon_hours * 3600.0
    rows: list[dict[str, Any]] = []
    for rule in state.limits.all():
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
            rows.append(item.as_dict())
    return rows


def _decision_rows(
    state: GatewayState, *, limit: int, workspace_id: str | None = None
) -> list[dict[str, Any]]:
    return state.decisions.latest(count=max(1, limit), workspace_id=workspace_id)


def _agent_events(
    state: GatewayState, *, limit: int, workspace_id: str | None = None
) -> list[dict[str, Any]]:
    stored = state.agent_events.list(workspace_id=workspace_id, limit=limit)
    if stored:
        return stored[-max(1, limit) :]
    events: list[dict[str, Any]] = []
    for (run_workspace, _session_id), orchestrator in state.agent_runs.items():
        if workspace_id is not None and run_workspace != (workspace_id or ""):
            continue
        events.extend(orchestrator.events.history(limit=limit))
    return events[-max(1, limit) :]


def _calibration_report(state: GatewayState, *, workspace_id: str | None = None) -> dict[str, Any]:
    records: list[SuccessRecord] = []
    for entry in state.decisions.all(limit=500, workspace_id=workspace_id):
        selected = entry.get("selected")
        if not isinstance(selected, dict):
            continue
        classification = entry.get("classification")
        task_type = "other"
        if isinstance(classification, dict):
            task_type = str(classification.get("task_type") or "other")
        verification = entry.get("verification")
        success = True
        if isinstance(verification, dict) and "passed" in verification:
            success = bool(verification.get("passed"))
        records.append(
            SuccessRecord(
                task_type=task_type,
                model=str(selected.get("model") or "unknown"),
                context_tokens=_as_int(entry.get("tokens")),
                step_index=_as_int(entry.get("step_index")),
                escalation_level=0,
                success=success,
            )
        )
    predictor = state.success_predictor
    bins: list[dict[str, Any]] = []
    for index in range(10):
        bins.append(
            {
                "lower": index / 10.0,
                "upper": (index + 1) / 10.0,
                "count": 0,
                "_prediction_sum": 0.0,
                "_success_sum": 0.0,
            }
        )
    for record in records:
        probability = predictor.predict(
            record.task_type,
            record.model,
            record.context_tokens,
            record.step_index,
            record.escalation_level,
        )
        bucket = bins[min(9, max(0, int(probability * 10)))]
        bucket["count"] = int(bucket["count"]) + 1
        bucket["_prediction_sum"] = float(bucket["_prediction_sum"]) + probability
        bucket["_success_sum"] = float(bucket["_success_sum"]) + (1.0 if record.success else 0.0)
    for bucket in bins:
        count = int(bucket["count"])
        bucket["mean_prediction"] = (
            round(float(bucket["_prediction_sum"]) / count, 4) if count else None
        )
        bucket["success_rate"] = round(float(bucket["_success_sum"]) / count, 4) if count else None
        bucket.pop("_prediction_sum", None)
        bucket.pop("_success_sum", None)
    metrics = predictor.metrics(records)
    return {
        "method": "platt",
        "samples": len(records),
        "bins": bins,
        "metrics": {name: round(value, 4) for name, value in metrics.items()},
        "calibration": list(predictor.calibration),
        "is_estimate": True,
    }


def _reports_payload(
    state: GatewayState, *, days: int, workspace_id: str | None = None
) -> dict[str, Any]:
    now = time.time()
    settings = state.config.report
    savings = build_savings_report(
        state.decisions.all(limit=2000, workspace_id=workspace_id),
        state.catalog,
        days=days,
        baseline_model=settings.baseline_model,
        baseline_price_in_usd_per_1k=settings.baseline_price_in_usd_per_1k,
        baseline_price_out_usd_per_1k=settings.baseline_price_out_usd_per_1k,
        seconds_saved_per_switch=settings.seconds_saved_per_switch,
    )
    today = datetime.fromtimestamp(now, tz=UTC).date().isoformat()
    return {
        "days": days,
        "gate": state.cost_gate.snapshot(now=now, workspace_id=workspace_id),
        "savings": savings.as_dict(),
        "forecasts": _forecast_rows(state, now=now),
        "quotas": _quota_rows(state, now=now),
        "calibration": _calibration_report(state, workspace_id=workspace_id),
        "provenance": {
            "stale": state.data_hub.stale({}, today=today),
            "note": "Collected facts expire; treat stale rows as unknown.",
        },
        "is_estimate": True,
    }


def _analytics_payload(
    state: GatewayState, *, days: int, workspace_id: str | None = None
) -> dict[str, Any]:
    now = time.time()
    settings = state.config.report
    savings = build_savings_report(
        state.decisions.all(limit=5000, workspace_id=workspace_id),
        state.catalog,
        days=days,
        baseline_model=settings.baseline_model,
        baseline_price_in_usd_per_1k=settings.baseline_price_in_usd_per_1k,
        baseline_price_out_usd_per_1k=settings.baseline_price_out_usd_per_1k,
        seconds_saved_per_switch=settings.seconds_saved_per_switch,
    )
    return build_analytics(
        decisions=state.decisions.all(limit=5000, workspace_id=workspace_id),
        quotas=_quota_rows(state, now=now),
        forecasts=_forecast_rows(state, now=now),
        savings=savings.as_dict(),
        days=days,
        now=now,
    )


def _task_rows(
    state: GatewayState, *, limit: int, workspace_id: str | None = None
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for task in state.tasks.list_tasks(limit=limit, workspace_id=workspace_id):
        item = task.as_dict()
        item["text"] = str(item.get("text", ""))[:300]
        rows.append(item)
    return rows


def _dashboard_payload(state: GatewayState, user: User | None) -> dict[str, Any]:
    now = time.time()
    max_decisions = state.config.studio.max_decisions
    workspace_id = user.workspace_id if user else None
    return {
        "user": _user_dict(user) if user else None,
        "onboarding": state.auth.onboarding(workspace_id),
        "mode": state.cost_gate.mode.value,
        "gate": state.cost_gate.snapshot(now=now, workspace_id=workspace_id),
        "quotas": _quota_rows(state, now=now),
        "forecasts": _forecast_rows(state, now=now),
        "circuits": state.breaker.snapshot(),
        "lab": state.router_lab.recent(limit=5, workspace_id=workspace_id),
        "providers": _provider_rows(state),
        "decisions": _decision_rows(state, limit=max_decisions, workspace_id=workspace_id),
        "agent_events": _agent_events(state, limit=max_decisions, workspace_id=workspace_id),
        "approvals": [
            record.as_dict()
            for record in state.approvals.list(state="pending", workspace_id=workspace_id, limit=50)
        ],
        "tasks": _task_rows(state, limit=10, workspace_id=workspace_id),
        "savings": {
            "requests": len(state.decisions.all(limit=2000, workspace_id=workspace_id)),
            "spent_today_usd": round(state.cost_gate.spent_today(now=now), 6),
            "remaining_cap_usd": round(state.cost_gate.remaining_cap(now=now), 6),
            "is_estimate": True,
        },
        "is_estimate": True,
    }


def _apply_mode(state: GatewayState, value: object) -> GateMode:
    mode_value = str(value)
    if mode_value not in _ALLOWED_MODES:
        raise OpenAIHTTPError(422, f"unknown mode: {mode_value}", code="invalid_mode")
    try:
        mode = state.cost_gate.set_mode(mode_value)
    except ModeChangeError as exc:
        raise OpenAIHTTPError(409, str(exc), code="mode_locked") from exc
    state.config.mode.free_only = mode == GateMode.FREE_ONLY
    state.config.mode.require_paid_consent = mode == GateMode.ASK_BEFORE_PAID
    return mode


def _apply_daily_cap(state: GatewayState, value: object) -> float:
    cap = _as_float(value)
    if cap is None or cap < 0:
        raise OpenAIHTTPError(422, "daily_cap_usd must be zero or greater", code="invalid_cap")
    try:
        applied = state.cost_gate.set_daily_cap(cap)
    except ModeChangeError as exc:
        raise OpenAIHTTPError(409, str(exc), code="cap_locked") from exc
    state.config.mode.daily_paid_cap_usd = applied
    return applied


def _apply_patterns(state: GatewayState, value: object) -> list[str]:
    if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
        raise OpenAIHTTPError(
            422, "private_patterns must be a list of strings", code="invalid_patterns"
        )
    patterns = [item.strip() for item in value if item.strip()]
    if len(patterns) > 200 or any(len(item) > 200 for item in patterns):
        raise OpenAIHTTPError(422, "private_patterns is too large", code="invalid_patterns")
    state.config.privacy.private_patterns = patterns
    state.privacy.private_patterns = tuple(patterns)
    return patterns


def _update_providers(state: GatewayState, value: object) -> None:
    if not isinstance(value, dict):
        raise OpenAIHTTPError(422, "providers must be an object", code="invalid_providers")
    planned: list[tuple[str, Any, dict[str, Any]]] = []
    for raw_name, patch in value.items():
        if not isinstance(patch, dict):
            continue
        name = str(raw_name)
        config = state.config.providers.get(name)
        if config is None:
            continue
        base_url = patch.get("base_url")
        if config.kind != "mock" and isinstance(base_url, str) and base_url.strip():
            try:
                validate_base_url(base_url.strip())
            except ValueError as exc:
                raise OpenAIHTTPError(422, str(exc), code="invalid_base_url") from exc
        planned.append((name, config, patch))
    for name, _config, patch in planned:
        api_key = patch.get("api_key")
        if isinstance(api_key, str) and api_key.strip():
            try:
                state.secrets.set(name, api_key.strip())
            except SecretStoreError as exc:
                raise OpenAIHTTPError(
                    503,
                    "secret store is unavailable; set a keyring or OPS_KEYSTORE_PASSWORD",
                    error_type="server_error",
                    code="secret_store_unavailable",
                ) from exc
        if patch.get("remove_key") is True:
            state.secrets.delete(name)
    changed = False
    for _name, config, patch in planned:
        if isinstance(patch.get("enabled"), bool):
            config.enabled = bool(patch["enabled"])
            changed = True
        if isinstance(patch.get("models"), list):
            config.models = [str(item) for item in patch["models"] if str(item).strip()]
            changed = True
        base_url = patch.get("base_url")
        if isinstance(base_url, str) and base_url.strip() and config.kind != "mock":
            config.base_url = base_url.strip()
            changed = True
    if changed:
        state.registry.rebuild()


@router.get("/v1/ops/auth/status")
async def auth_status(request: Request) -> dict[str, Any]:
    state = _state(request)
    session = _session(state, request, required=False)
    return {
        "enabled": state.config.auth.enabled,
        "has_users": state.auth.has_users(),
        "signed_in": session is not None,
        "user": _user_dict(session.user) if session else None,
    }


@router.post("/v1/ops/auth/signup")
async def auth_signup(request: Request, payload: Credentials) -> JSONResponse:
    state = _state(request)
    if not state.config.auth.enabled:
        raise OpenAIHTTPError(403, "accounts are disabled", code="auth_disabled")
    if state.auth.has_users():
        raise OpenAIHTTPError(
            403, "setup already completed; sign in instead", code="setup_already_completed"
        )
    try:
        user = state.auth.create_user(payload.email, payload.password, is_admin=True)
    except AuthError as exc:
        raise _auth_error(exc) from exc
    grant = state.auth.create_session(user, ttl_seconds=state.config.auth.session_ttl_seconds)
    body = _grant_payload(grant)
    body["onboarding"] = state.auth.onboarding(user.workspace_id)
    return _cookie_response(state, body, token=grant.token, expires_at=grant.expires_at)


@router.post("/v1/ops/auth/login")
async def auth_login(request: Request, payload: Credentials) -> JSONResponse:
    state = _state(request)
    if not state.config.auth.enabled:
        raise OpenAIHTTPError(403, "accounts are disabled", code="auth_disabled")
    try:
        user = state.auth.authenticate(payload.email, payload.password)
    except AuthError as exc:
        raise _auth_error(exc) from exc
    grant = state.auth.create_session(user, ttl_seconds=state.config.auth.session_ttl_seconds)
    body = _grant_payload(grant)
    body["onboarding"] = state.auth.onboarding(user.workspace_id)
    return _cookie_response(state, body, token=grant.token, expires_at=grant.expires_at)


@router.post("/v1/ops/auth/logout")
async def auth_logout(request: Request) -> JSONResponse:
    state = _state(request)
    session = _session(state, request, required=False)
    if session is not None:
        _require_csrf(state, request, session)
        token = request.cookies.get(state.config.auth.cookie_name)
        state.auth.revoke_session(token)
    response = JSONResponse({"signed_out": True})
    response.delete_cookie(state.config.auth.cookie_name, path="/")
    return response


@router.get("/v1/ops/auth/session")
async def auth_session(request: Request) -> dict[str, Any]:
    state = _state(request)
    session = _session(state, request)
    workspace_id = session.user.workspace_id if session else None
    include_members = (
        session is not None and ROLE_RANK.get(session.user.role, -1) >= ROLE_RANK["admin"]
    )
    return {
        "user": _user_dict(session.user) if session else None,
        "csrf": session.csrf if session else None,
        "expires_at": session.expires_at if session else None,
        "onboarding": state.auth.onboarding(workspace_id),
        "settings": state.auth.settings(workspace_id),
        "members": [_user_dict(member) for member in state.auth.members(workspace_id)]
        if include_members
        else [],
    }


@router.post("/v1/ops/auth/verify/request")
async def auth_verify_request(request: Request) -> dict[str, Any]:
    state = _state(request)
    if not state.config.auth.enabled:
        raise OpenAIHTTPError(403, "accounts are disabled", code="auth_disabled")
    session = _session(state, request, allow_local=False)
    assert session is not None
    _require_csrf(state, request, session)
    if session.user.email_verified:
        return {"sent": False, "verified": True, "expires_at": None}
    token, expires_at = state.auth.issue_token(
        session.user.email,
        "email_verify",
        ttl_seconds=state.config.auth.verification_ttl_seconds,
    )
    state.auth.record_audit(
        session.user.workspace_id,
        session.user.id,
        "auth.email_verify.requested",
        target=session.user.id,
    )
    payload = _token_response(state, token, expires_at)
    payload["verified"] = False
    return payload


@router.post("/v1/ops/auth/verify/confirm")
async def auth_verify_confirm(request: Request, payload: TokenPayload) -> dict[str, Any]:
    state = _state(request)
    if not state.config.auth.enabled:
        raise OpenAIHTTPError(403, "accounts are disabled", code="auth_disabled")
    try:
        user = state.auth.verify_email(payload.token)
    except AuthError as exc:
        raise _auth_error(exc) from exc
    return {"verified": True, "user": _user_dict(user)}


@router.post("/v1/ops/auth/recover")
async def auth_recover(request: Request, payload: EmailPayload) -> dict[str, Any]:
    state = _state(request)
    if not state.config.auth.enabled:
        raise OpenAIHTTPError(403, "accounts are disabled", code="auth_disabled")
    try:
        state.auth.issue_token(
            payload.email,
            "password_reset",
            ttl_seconds=state.config.auth.reset_ttl_seconds,
        )
    except AuthError:
        pass
    return {
        "sent": True,
        "expires_at": None,
        "delivery": "out_of_band",
        "local_recovery": "ops auth reset --email <email>",
    }


@router.post("/v1/ops/auth/reset")
async def auth_reset(request: Request, payload: ResetPayload) -> dict[str, Any]:
    state = _state(request)
    if not state.config.auth.enabled:
        raise OpenAIHTTPError(403, "accounts are disabled", code="auth_disabled")
    try:
        user = state.auth.reset_password_with_token(payload.token, payload.password)
    except AuthError as exc:
        raise _auth_error(exc) from exc
    return {"reset": True, "user": _user_dict(user)}


@router.post("/v1/ops/auth/members")
async def auth_invite(request: Request, payload: InvitePayload) -> dict[str, Any]:
    state = _state(request)
    session = _session(state, request, allow_local=False)
    assert session is not None
    _require_csrf(state, request, session)
    _require_role(state, session, "admin")
    if payload.role not in ROLES:
        raise OpenAIHTTPError(422, f"unknown role: {payload.role}", code="invalid_role")
    if payload.role == "owner" and session.user.role != "owner":
        raise OpenAIHTTPError(403, "only the owner can add another owner", code="forbidden")
    try:
        user = state.auth.create_user(
            payload.email,
            payload.password,
            role=payload.role,
            workspace_id=session.user.workspace_id,
        )
    except AuthError as exc:
        raise _auth_error(exc) from exc
    state.auth.record_audit(
        session.user.workspace_id,
        session.user.id,
        "member.invited",
        target=user.id,
        metadata={"role": user.role},
    )
    return {"member": _user_dict(user)}


@router.get("/v1/ops/auth/members")
async def auth_members(request: Request) -> dict[str, Any]:
    state = _state(request)
    session = _session(state, request, allow_local=False)
    assert session is not None
    _require_role(state, session, "admin")
    return {
        "workspace_id": session.user.workspace_id,
        "members": [_user_dict(member) for member in state.auth.members(session.user.workspace_id)],
    }


@router.put("/v1/ops/auth/members/{user_id}/role")
async def auth_member_role(request: Request, user_id: str, payload: RolePayload) -> dict[str, Any]:
    state = _state(request)
    session = _session(state, request, allow_local=False)
    assert session is not None
    _require_csrf(state, request, session)
    if payload.role not in ROLES:
        raise OpenAIHTTPError(422, f"unknown role: {payload.role}", code="invalid_role")
    try:
        member = state.auth.set_member_role(session.user, user_id, payload.role)
    except AuthError as exc:
        raise _auth_error(exc) from exc
    return {"member": _user_dict(member)}


@router.get("/v1/ops/auth/audit")
async def auth_audit(request: Request, limit: int = 50) -> dict[str, Any]:
    state = _state(request)
    session = _session(state, request, allow_local=False)
    assert session is not None
    _require_role(state, session, "admin")
    return {
        "workspace_id": session.user.workspace_id,
        "events": state.auth.audit_events(session.user.workspace_id, limit=limit),
    }


@router.get("/v1/ops/account/export")
async def account_export(request: Request) -> dict[str, Any]:
    state = _state(request)
    session = _session(state, request, allow_local=False)
    workspace_id = session.user.workspace_id if session else state.auth.default_workspace_id()
    user_id = session.user.id if session else "local"
    projects = state.projects.list_projects(workspace_id, include_archived=True, limit=500)
    tasks = state.tasks.list_tasks(limit=500, workspace_id=workspace_id)
    workflows = [
        state.workflows.snapshot(workflow.workflow_id, workspace_id=workspace_id)
        for workflow in state.workflows.list_workflows(workspace_id=workspace_id, limit=200)
    ]
    memory = state.project_memory.list_all_entries(
        workspace_id=workspace_id, user_id=user_id, limit=5000
    )
    return {
        "schema": "ops.account-export.v1",
        "generated_at": datetime.now(UTC).isoformat(),
        "workspace_id": workspace_id,
        "account": _user_dict(session.user) if session else None,
        "preferences": {
            "onboarding": state.auth.onboarding(workspace_id),
            "settings": state.auth.settings(workspace_id),
        },
        "projects": [project.as_dict() for project in projects],
        "tasks": [task.as_dict() for task in tasks],
        "memory_entries": [entry.as_dict() for entry in memory],
        "workflows": workflows,
        "redactions": [
            "password hashes",
            "session and reset tokens",
            "API keys and provider credentials",
            "other workspace members",
            "server files outside the workspace",
        ],
        "is_estimate": False,
    }


@router.delete("/v1/ops/auth/account")
async def auth_delete_account(request: Request, payload: DeleteAccountPayload) -> JSONResponse:
    state = _state(request)
    session = _session(state, request, allow_local=False)
    assert session is not None
    _require_csrf(state, request, session)
    try:
        state.auth.authenticate(session.user.email, payload.password)
        state.auth.delete_account(session.user)
    except AuthError as exc:
        raise _auth_error(exc) from exc
    response = JSONResponse({"deleted": True})
    response.delete_cookie(state.config.auth.cookie_name, path="/")
    return response


@router.get("/v1/ops/studio/onboarding")
async def onboarding_get(request: Request) -> dict[str, Any]:
    state = _state(request)
    session = _session(state, request)
    return {
        "onboarding": state.auth.onboarding(session.user.workspace_id if session else None),
        "mode": state.cost_gate.mode.value,
        "providers": _provider_rows(state),
    }


@router.put("/v1/ops/studio/onboarding")
async def onboarding_put(request: Request, payload: dict[str, Any]) -> dict[str, Any]:
    state = _state(request)
    session = _session(state, request)
    _require_csrf(state, request, session)
    _require_role(state, session, "developer")
    if "mode" in payload:
        _apply_mode(state, payload["mode"])
    provider = payload.get("provider")
    if isinstance(provider, str) and provider.strip():
        config = state.config.providers.get(provider)
        if config is None:
            raise OpenAIHTTPError(422, f"unknown provider: {provider}", code="invalid_provider")
        if not config.enabled:
            config.enabled = True
            state.registry.rebuild()
    ollama_model = payload.get("ollama_model")
    if (
        isinstance(ollama_model, str)
        and ollama_model.strip()
        and "ollama" in state.config.providers
    ):
        state.config.providers["ollama"].models = [ollama_model.strip()]
        state.registry.rebuild()
    workspace_id = session.user.workspace_id if session else None
    allowed = {
        key: value for key, value in payload.items() if key in state.auth.onboarding(workspace_id)
    }
    onboarding = state.auth.update_onboarding(allowed, workspace_id)
    return {"onboarding": onboarding, "mode": state.cost_gate.mode.value}


@router.get("/v1/ops/studio/dashboard")
async def studio_dashboard(request: Request) -> dict[str, Any]:
    state = _state(request)
    session = _session(state, request)
    return _dashboard_payload(state, session.user if session else None)


@router.get("/v1/ops/studio/actions")
async def studio_actions(request: Request) -> dict[str, Any]:
    state = _state(request)
    session = _session(state, request)
    workspace_id = session.user.workspace_id if session else None
    scoped = [event for event in state.studio_actions if event.get("workspace_id") == workspace_id]
    return {"actions": scoped[-100:]}


@router.post("/v1/ops/studio/actions")
async def studio_action(request: Request, payload: dict[str, Any]) -> dict[str, Any]:
    state = _state(request)
    session = _session(state, request)
    _require_csrf(state, request, session)
    _require_role(state, session, "developer")
    workspace_id = session.user.workspace_id if session else None
    session_id = str(payload.get("session_id") or "studio-live").strip()
    action = str(payload.get("action") or "").strip()
    control = dict(state.studio_controls.get(studio_control_key(workspace_id, session_id)) or {})
    model = str(payload.get("model") or "").strip()
    if action == "pause":
        control["paused"] = True
    elif action == "resume":
        control["paused"] = False
    elif action in {"pin", "force-switch"}:
        if not model:
            raise OpenAIHTTPError(422, "model is required", code="invalid_action")
        if state.registry.find_model(model) is None:
            raise OpenAIHTTPError(404, f"model not found: {model}", code="not_found")
        if action == "pin":
            control["pinned_model"] = model
        else:
            control["force_switch"] = model
    elif action == "unpin":
        control.pop("pinned_model", None)
    elif action == "approve-paid":
        try:
            state.cost_gate.grant_consent(studio_consent_key(workspace_id, session_id))
        except GateError as exc:
            raise OpenAIHTTPError(409, str(exc), code="consent_refused") from exc
    else:
        raise OpenAIHTTPError(422, f"unknown action: {action}", code="invalid_action")
    event = {
        "at": datetime.now(UTC).isoformat(),
        "workspace_id": workspace_id,
        "session_id": session_id,
        "action": action,
        "model": model or None,
        "by": session.user.email if session else "local",
    }
    state.save_studio_control(workspace_id, session_id, control)
    state.record_studio_action(event)
    return {
        "action": event,
        "control": control,
        "gate": state.cost_gate.snapshot(workspace_id=workspace_id),
    }


@router.get("/v1/ops/studio/settings")
async def studio_settings(request: Request) -> dict[str, Any]:
    state = _state(request)
    session = _session(state, request)
    workspace_id = session.user.workspace_id if session else None
    return {
        "settings": state.auth.settings(workspace_id),
        "mode": state.cost_gate.mode.value,
        "gate": state.cost_gate.snapshot(workspace_id=workspace_id),
        "privacy": state.privacy.as_dict(),
        "providers": _provider_rows(state),
    }


@router.put("/v1/ops/studio/settings")
async def studio_settings_put(request: Request, payload: dict[str, Any]) -> dict[str, Any]:
    state = _state(request)
    session = _session(state, request)
    _require_csrf(state, request, session)
    _require_role(state, session, "developer")
    if "providers" in payload:
        _require_role(state, session, "admin")
    stored: dict[str, Any] = {}
    if "mode" in payload:
        stored["mode"] = _apply_mode(state, payload["mode"]).value
    if "daily_cap_usd" in payload:
        stored["daily_cap_usd"] = _apply_daily_cap(state, payload["daily_cap_usd"])
    if "private_patterns" in payload:
        stored["private_patterns"] = _apply_patterns(state, payload["private_patterns"])
    theme = payload.get("theme")
    if isinstance(theme, str) and theme in {"dark", "light", "system"}:
        stored["theme"] = theme
    if isinstance(payload.get("telemetry_opt_in"), bool):
        stored["telemetry_opt_in"] = bool(payload["telemetry_opt_in"])
    if "providers" in payload:
        _update_providers(state, payload["providers"])
    workspace_id = session.user.workspace_id if session else None
    settings = state.auth.update_settings(stored, workspace_id)
    return {
        "settings": settings,
        "mode": state.cost_gate.mode.value,
        "gate": state.cost_gate.snapshot(workspace_id=workspace_id),
        "providers": _provider_rows(state),
    }


@router.post("/v1/ops/studio/providers/{name}/test")
async def studio_provider_test(request: Request, name: str) -> dict[str, Any]:
    state = _state(request)
    session = _session(state, request)
    _require_csrf(state, request, session)
    _require_role(state, session, "admin")
    config = state.config.providers.get(name)
    if config is None:
        raise OpenAIHTTPError(404, f"unknown provider: {name}", code="not_found")
    health = state.registry.health().get(name) if config.enabled else None
    return {
        "provider": name,
        "enabled": config.enabled,
        "key_present": _has_secret(state, name),
        "capabilities": provider_capabilities(config),
        "health": health,
        "checked": "configuration",
        "live": False,
        "note": "Local config check only; use the separate probe for a live model-list check.",
        "is_estimate": True,
    }


@router.post("/v1/ops/studio/providers/{name}/probe")
async def studio_provider_probe(request: Request, name: str) -> dict[str, Any]:
    state = _state(request)
    session = _session(state, request)
    _require_csrf(state, request, session)
    _require_role(state, session, "admin")
    config = state.config.providers.get(name)
    if config is None:
        raise OpenAIHTTPError(404, f"unknown provider: {name}", code="not_found")
    if not config.enabled:
        raise OpenAIHTTPError(409, f"provider is disabled: {name}", code="provider_disabled")
    provider = state.registry.get(name)
    base = {
        "provider": name,
        "enabled": True,
        "key_present": _has_secret(state, name),
        "capabilities": provider_capabilities(config),
        "checked": "live",
        "live": True,
        "is_estimate": False,
    }
    try:
        models = await provider.list_models()
    except ProviderError as exc:
        state.logger.warning("provider_probe_failed", provider=name, kind=exc.kind)
        return {
            **base,
            "status": "failed",
            "error_kind": exc.kind,
            "message": exc.public_message(),
            "model_count": 0,
            "models_written": 0,
            "note": "Live model-list probe failed; no chat request was sent.",
        }
    written = state.catalog.upsert_many(models)
    state.logger.info("provider_probe_ok", provider=name, models=len(models))
    return {
        **base,
        "status": "ok",
        "model_count": len(models),
        "models_written": written,
        "models": [model.id for model in models],
        "note": "Live model-list probe only; no chat completion or paid generation was sent.",
    }


@router.get("/v1/ops/studio/reports")
async def studio_reports(request: Request) -> dict[str, Any]:
    state = _state(request)
    session = _session(state, request)
    workspace_id = session.user.workspace_id if session else None
    days = _as_int(request.query_params.get("days")) or state.config.report.default_days
    return _reports_payload(state, days=days, workspace_id=workspace_id)


@router.get("/v1/ops/analytics")
async def studio_analytics(request: Request) -> dict[str, Any]:
    state = _state(request)
    session = _session(state, request)
    workspace_id = session.user.workspace_id if session else None
    days = _as_int(request.query_params.get("days")) or state.config.report.default_days
    return _analytics_payload(state, days=days, workspace_id=workspace_id)


@router.post("/v1/ops/analytics/export-preview")
async def studio_analytics_export(request: Request) -> dict[str, Any]:
    state = _state(request)
    session = _session(state, request)
    _require_csrf(state, request, session)
    opt_in = bool(
        state.auth.settings(session.user.workspace_id if session else None).get("telemetry_opt_in")
    )
    if not opt_in:
        raise OpenAIHTTPError(
            409,
            "enable telemetry opt-in in Settings before previewing an export",
            code="telemetry_opt_in_required",
        )
    days = _as_int(request.query_params.get("days")) or state.config.report.default_days
    workspace_id = session.user.workspace_id if session else None
    return build_export_preview(
        _analytics_payload(state, days=days, workspace_id=workspace_id), opt_in=True
    )


@router.get("/v1/ops/events")
async def ops_events(request: Request) -> StreamingResponse:
    state = _state(request)
    session = _session(state, request)
    workspace_id = session.user.workspace_id if session else None
    once = request.query_params.get("once") in {"1", "true", "yes"}
    session_filter = str(request.query_params.get("session_id") or "").strip() or None
    interval = state.config.studio.event_interval_seconds
    raw_last = request.headers.get("last-event-id") or request.query_params.get("last_event_id")
    has_last_event_id = raw_last is not None and str(raw_last).strip() != ""
    try:
        last_event_id = max(0, int(str(raw_last or "0")))
    except ValueError:
        last_event_id = 0

    def _snapshot_payload() -> dict[str, Any]:
        now = time.time()
        return {
            "type": "snapshot",
            "at": datetime.fromtimestamp(now, tz=UTC).isoformat(),
            "data": {
                "mode": state.cost_gate.mode.value,
                "gate": state.cost_gate.snapshot(now=now, workspace_id=workspace_id),
                "quotas": _quota_rows(state, now=now),
                "forecasts": _forecast_rows(state, now=now),
                "decisions": _decision_rows(state, limit=5, workspace_id=workspace_id),
                "agent_events": _agent_events(state, limit=5, workspace_id=workspace_id),
                "is_estimate": True,
            },
        }

    async def stream() -> Any:
        nonlocal last_event_id
        if not has_last_event_id:
            yield f"id: 0\ndata: {json.dumps(_snapshot_payload())}\n\n".encode()
        while True:
            if await request.is_disconnected():
                break
            rows = state.agent_events.list_since(
                after_id=last_event_id,
                session_id=session_filter,
                workspace_id=workspace_id,
                limit=500,
            )
            for event in rows:
                event_id = int(event["id"])
                payload = {
                    "type": "agent_event",
                    "at": event.get("created_at") or datetime.now(UTC).isoformat(),
                    "data": event,
                }
                last_event_id = event_id
                yield f"id: {event_id}\ndata: {json.dumps(payload)}\n\n".encode()
            if once:
                break
            if len(rows) == 500:
                continue
            await asyncio.sleep(interval)

    return StreamingResponse(
        stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
            "Connection": "keep-alive",
        },
    )
