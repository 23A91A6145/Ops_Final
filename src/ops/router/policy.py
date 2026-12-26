from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from ops.catalog.store import CatalogStore
from ops.config import AppConfig
from ops.gate.privacy import PrivacyGate
from ops.providers.base import ChatRequest, ModelInfo, ProviderError
from ops.providers.registry import ProviderRegistry
from ops.quota.tracker import QuotaTracker
from ops.router.bandit import ThompsonBandit
from ops.router.classifier import Classification, classify_task
from ops.router.predict import SuccessPredictor
from ops.router.priors import Priors
from ops.router.scoring import base_score, score_candidate

VIRTUAL_MODELS = {"auto", "private", "cheap", "fast"}


@dataclass(frozen=True)
class Candidate:
    provider: str
    model: str
    reason: str
    score: float
    info: ModelInfo | None = None
    terms: tuple[tuple[str, float], ...] = ()
    fit: float | None = None
    exploration: float | None = None


@dataclass(frozen=True)
class Drop:
    provider: str
    model: str
    reason: str

    def as_dict(self) -> dict[str, str]:
        return {"provider": self.provider, "model": self.model, "reason": self.reason}


@dataclass(frozen=True)
class _Eligible:
    provider: str
    info: ModelInfo
    reason: str


def is_virtual(model: str) -> bool:
    return model in VIRTUAL_MODELS or model.startswith("ops/")


def short_alias(model: str) -> str:
    return model.split("/", 1)[-1] if "/" in model else model


def _ops_value(request: ChatRequest, *names: str) -> Any:
    values = request.ops or {}
    for name in names:
        if name in values and values[name] is not None:
            return values[name]
    return None


def _pin(request: ChatRequest) -> str | None:
    value = _ops_value(request, "pin", "pinned_model")
    if value:
        return str(value)
    if not is_virtual(request.model):
        return request.model
    return None


def _private(request: ChatRequest, alias: str) -> bool:
    value = _ops_value(request, "private", "private_session")
    return bool(value) or alias == "private"


def _allow_paid(request: ChatRequest) -> bool:
    return bool(_ops_value(request, "allow_paid", "paid_consent"))


def _matches_pin(model_id: str, pin: str) -> bool:
    return model_id == pin or model_id.endswith(f"/{pin}")


def filter_candidates(
    request: ChatRequest,
    registry: ProviderRegistry,
    catalog: CatalogStore,
    tracker: QuotaTracker,
    config: AppConfig,
    *,
    est_tokens: int = 0,
    private: bool | None = None,
    allow_paid: bool | None = None,
    privacy_gate: PrivacyGate | None = None,
) -> tuple[list[Candidate], list[Drop]]:
    alias = short_alias(request.model)
    pin = _pin(request)
    is_private = _private(request, alias) if private is None else private
    paid_allowed = _allow_paid(request) if allow_paid is None else allow_paid
    reasons: list[str] = ["quality and availability"]
    dropped: list[Drop] = []
    kept: list[Candidate] = []

    for model in sorted(_all_models(registry, catalog), key=lambda item: (item.provider, item.id)):
        provider = _provider_for_model(model, registry)
        if provider is None:
            dropped.append(Drop(model.provider, model.id, "provider not enabled"))
            continue
        provider_config = config.providers.get(provider)
        if provider_config is None or not provider_config.enabled:
            dropped.append(Drop(provider, model.id, "provider disabled"))
            continue
        if config.mode.local_only and not _is_local(provider, provider_config.base_url or ""):
            dropped.append(Drop(provider, model.id, "local_only blocks remote provider"))
            continue
        if config.mode.free_only and not model.free:
            dropped.append(Drop(provider, model.id, "free_only excludes paid model"))
            continue
        if (
            not config.mode.free_only
            and not model.free
            and config.mode.require_paid_consent
            and not paid_allowed
        ):
            dropped.append(Drop(provider, model.id, "paid consent required"))
            continue
        if not config.privacy.allow_feedback_models and model.feedback_possible:
            dropped.append(Drop(provider, model.id, "feedback model blocked for privacy"))
            continue
        local = _is_local(provider, provider_config.base_url or "")
        if is_private and privacy_gate is not None:
            privacy_decision = privacy_gate.decide(provider, private=True, local=local)
            if not privacy_decision.allowed:
                dropped.append(Drop(provider, model.id, privacy_decision.reason))
                continue
        elif is_private and not local and model.feedback_possible:
            dropped.append(
                Drop(provider, model.id, "private session requires local or no-training model")
            )
            continue
        if request.tools and not model.tools:
            dropped.append(
                Drop(provider, model.id, "tools requested but model does not support tools")
            )
            continue
        context_window = model.context_window or provider_config.context_window
        if context_window is None:
            if config.router.unknown_context_fail_closed:
                dropped.append(Drop(provider, model.id, "context window UNKNOWN"))
                continue
        else:
            needed = est_tokens + config.index.output_reserve_tokens
            if needed > context_window:
                dropped.append(
                    Drop(
                        provider,
                        model.id,
                        f"context window {context_window} cannot fit {needed} tokens",
                    )
                )
                continue
        if pin and not _matches_pin(model.id, pin):
            dropped.append(Drop(provider, model.id, "user pin excludes model"))
            continue
        available, reason, retry_at = tracker.can_serve(provider, model.id, est_tokens)
        if not available:
            detail = reason
            if retry_at is not None:
                detail = f"{reason}; retry at {retry_at:.0f}"
            dropped.append(Drop(provider, model.id, detail))
            continue
        item_reasons = list(reasons)
        if reason and reason != "available" and reason != "no usage recorded":
            item_reasons.append(reason)
        kept.append(Candidate(provider, model.id, ", ".join(item_reasons), 0.0, info=model))
    return kept, dropped


def select_candidates(
    request: ChatRequest,
    registry: ProviderRegistry,
    catalog: CatalogStore,
    tracker: QuotaTracker,
    config: AppConfig,
    *,
    limit: int = 4,
    priors: Priors | None = None,
    classification: Classification | None = None,
    est_tokens: int = 0,
    bandit: ThompsonBandit | None = None,
    predictor: SuccessPredictor | None = None,
    step_index: int = 0,
    level: int = 0,
    private: bool | None = None,
    allow_paid: bool | None = None,
    privacy_gate: PrivacyGate | None = None,
) -> list[Candidate]:
    task = classification or classify_task(request, config=config.router)
    prior_set = priors or Priors([])
    eligible, dropped = filter_candidates(
        request,
        registry,
        catalog,
        tracker,
        config,
        est_tokens=est_tokens,
        private=private,
        allow_paid=allow_paid,
        privacy_gate=privacy_gate,
    )
    if not eligible:
        sample = ", ".join(item.reason for item in dropped[:3]) or "unknown constraint"
        raise ProviderError(
            "invalid",
            f"no enabled model can serve '{request.model}' under current constraints: {sample}",
            status_code=400,
            provider="ops",
            model=request.model,
        )
    candidates = score_candidates(
        eligible,
        request,
        tracker,
        config,
        task=task,
        priors=prior_set,
        bandit=bandit,
        predictor=predictor,
        est_tokens=est_tokens,
        step_index=step_index,
        level=level,
    )
    return candidates[:limit]


def score_candidates(
    eligible: list[Candidate],
    request: ChatRequest,
    tracker: QuotaTracker,
    config: AppConfig,
    *,
    task: Classification | None = None,
    priors: Priors | None = None,
    bandit: ThompsonBandit | None = None,
    predictor: SuccessPredictor | None = None,
    est_tokens: int = 0,
    step_index: int = 0,
    level: int = 0,
) -> list[Candidate]:
    alias = short_alias(request.model)
    classification = task or classify_task(request, config=config.router)
    prior_set = priors or Priors([])
    best_base = max(base_score(item.info, alias, request)[0] for item in eligible if item.info)
    candidates: list[Candidate] = []
    for item in eligible:
        if item.info is None:
            continue
        breakdown = score_candidate(
            item.info,
            classification,
            alias,
            request,
            prior_set,
            config.router,
            best_base=best_base,
            bandit=bandit,
            predictor=predictor,
            tracker=tracker,
            est_tokens=est_tokens,
            step_index=step_index,
            level=level,
        )
        reasons = list(breakdown.reasons) or [item.reason]
        fit = None
        exploration = None
        for term, value in breakdown.terms:
            if term == "fit":
                fit = value / max(config.router.fit, 1e-9)
            if term == "explore":
                exploration = value / max(config.router.explore, 1e-9)
        candidates.append(
            Candidate(
                provider=item.provider,
                model=item.info.id,
                reason=", ".join(reasons),
                score=breakdown.total,
                info=item.info,
                terms=breakdown.terms,
                fit=fit,
                exploration=exploration,
            )
        )
    return sorted(
        candidates, key=lambda item: (-item.score, item.info.latency_ms if item.info else 0.0)
    )


def _all_models(registry: ProviderRegistry, catalog: CatalogStore) -> list[ModelInfo]:
    merged: dict[str, ModelInfo] = {}
    for model in catalog.list_models():
        merged[model.id] = model
    for model in registry.models():
        merged.setdefault(model.id, model)
    return list(merged.values())


def _provider_for_model(model: ModelInfo, registry: ProviderRegistry) -> str | None:
    if model.provider in registry.enabled():
        return model.provider
    return None


def _is_local(provider: str, base_url: str) -> bool:
    if provider in {"mock", "ollama"}:
        return True
    lower = base_url.lower()
    return lower.startswith("http://127.0.0.1") or lower.startswith("http://localhost")
