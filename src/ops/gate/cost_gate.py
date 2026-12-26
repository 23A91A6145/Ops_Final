"""Free-only and paid consent enforcement with a cross-session daily cap."""

from __future__ import annotations

import json
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from enum import StrEnum
from pathlib import Path
from typing import Any

DEFAULT_DAILY_CAP_USD = 0.0
DEFAULT_CONSENT_TTL_SECONDS = 3600.0
_EPSILON = 1e-9


class GateMode(StrEnum):
    FREE_ONLY = "free_only"
    ASK_BEFORE_PAID = "ask_before_paid"
    PAID_ALLOWED = "paid_allowed"


class GateError(RuntimeError):
    pass


class ModeChangeError(GateError):
    pass


class CapExceeded(GateError):
    pass


def mode_from_config(*, free_only: bool, require_paid_consent: bool) -> GateMode:
    if free_only:
        return GateMode.FREE_ONLY
    if require_paid_consent:
        return GateMode.ASK_BEFORE_PAID
    return GateMode.PAID_ALLOWED


@dataclass(frozen=True)
class CostEstimate:
    provider: str
    model: str
    prompt_tokens: int
    completion_tokens: int
    price_in_usd_per_1k: float
    price_out_usd_per_1k: float
    cost_usd: float
    paid: bool
    price_known: bool
    is_estimate: bool = True

    @property
    def total_tokens(self) -> int:
        return max(0, self.prompt_tokens) + max(0, self.completion_tokens)

    def as_dict(self) -> dict[str, object]:
        return {
            "provider": self.provider,
            "model": self.model,
            "prompt_tokens": self.prompt_tokens,
            "completion_tokens": self.completion_tokens,
            "total_tokens": self.total_tokens,
            "price_in_usd_per_1k": self.price_in_usd_per_1k,
            "price_out_usd_per_1k": self.price_out_usd_per_1k,
            "cost_usd": round(self.cost_usd, 6),
            "paid": self.paid,
            "price_known": self.price_known,
            "is_estimate": self.is_estimate,
        }


@dataclass(frozen=True)
class GateDecision:
    allowed: bool
    reason: str
    needs_consent: bool
    mode: GateMode
    remaining_cap_usd: float

    def as_dict(self) -> dict[str, object]:
        return {
            "allowed": self.allowed,
            "reason": self.reason,
            "needs_consent": self.needs_consent,
            "mode": self.mode.value,
            "remaining_cap_usd": round(self.remaining_cap_usd, 6),
        }


@dataclass(frozen=True)
class Consent:
    session_id: str
    granted_at: float
    expires_at: float
    cap_usd: float

    def as_dict(self) -> dict[str, object]:
        return {
            "session_id": self.session_id,
            "granted_at": self.granted_at,
            "expires_at": self.expires_at,
            "cap_usd": self.cap_usd,
        }


def _utc_day(now: float) -> str:
    return datetime.fromtimestamp(now, tz=UTC).date().isoformat()


class CostGate:
    """Enforces free-only mode, per-session consent, and a daily spend cap."""

    def __init__(
        self,
        mode: GateMode | str = GateMode.FREE_ONLY,
        *,
        daily_cap_usd: float = DEFAULT_DAILY_CAP_USD,
        consent_ttl_seconds: float = DEFAULT_CONSENT_TTL_SECONDS,
        store_path: str | Path | None = None,
        clock: Callable[[], float] | None = None,
    ) -> None:
        self.mode = GateMode(mode)
        self.daily_cap_usd = max(0.0, float(daily_cap_usd))
        self.consent_ttl_seconds = max(1.0, float(consent_ttl_seconds))
        self.store_path = Path(store_path) if store_path else None
        self._clock = clock or time.time
        self._run_active = False
        self._spend: list[dict[str, Any]] = []
        self._consents: dict[str, dict[str, Any]] = {}
        self._load()

    @classmethod
    def from_config(cls, config: Any, *, store_path: str | Path | None = None) -> CostGate:
        return cls(
            mode_from_config(
                free_only=bool(config.mode.free_only),
                require_paid_consent=bool(config.mode.require_paid_consent),
            ),
            daily_cap_usd=float(config.mode.daily_paid_cap_usd),
            consent_ttl_seconds=float(config.mode.paid_consent_ttl_seconds),
            store_path=store_path,
        )

    def _now(self, now: float | None) -> float:
        return self._clock() if now is None else now

    @staticmethod
    def _consent_key(session_id: str, workspace_id: str | None = None) -> str:
        if workspace_id is None:
            return session_id
        return f"{workspace_id}::{session_id}"

    def _load(self) -> None:
        if self.store_path is None or not self.store_path.exists():
            return
        try:
            raw = json.loads(self.store_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return
        if not isinstance(raw, dict):
            return
        spend = raw.get("spend")
        if isinstance(spend, list):
            self._spend = [item for item in spend if isinstance(item, dict)]
        consents = raw.get("consents")
        if isinstance(consents, dict):
            self._consents = {
                str(key): value for key, value in consents.items() if isinstance(value, dict)
            }

    def _save(self) -> None:
        if self.store_path is None:
            return
        self.store_path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "version": 1,
            "mode": self.mode.value,
            "spend": self._spend[-5000:],
            "consents": self._consents,
        }
        temporary = self.store_path.with_suffix(self.store_path.suffix + ".tmp")
        temporary.write_text(json.dumps(payload, sort_keys=True), encoding="utf-8")
        temporary.replace(self.store_path)

    def estimate(
        self,
        provider: str,
        model: str,
        *,
        prompt_tokens: int,
        completion_tokens: int,
        price_in_usd_per_1k: float | None,
        price_out_usd_per_1k: float | None,
        free: bool,
    ) -> CostEstimate:
        price_in = max(0.0, float(price_in_usd_per_1k or 0.0))
        price_out = max(0.0, float(price_out_usd_per_1k or 0.0))
        price_known = price_in_usd_per_1k is not None and price_out_usd_per_1k is not None
        cost = (
            max(0, prompt_tokens) / 1000.0 * price_in
            + max(0, completion_tokens) / 1000.0 * price_out
        )
        return CostEstimate(
            provider=provider,
            model=model,
            prompt_tokens=max(0, prompt_tokens),
            completion_tokens=max(0, completion_tokens),
            price_in_usd_per_1k=price_in,
            price_out_usd_per_1k=price_out,
            cost_usd=0.0 if free else max(0.0, cost),
            paid=not free,
            price_known=price_known,
        )

    def spent_today(self, *, now: float | None = None) -> float:
        day = _utc_day(self._now(now))
        total = 0.0
        for item in self._spend:
            try:
                timestamp = float(item.get("timestamp", 0.0))
                cost = float(item.get("cost_usd", 0.0))
            except (TypeError, ValueError):
                continue
            if _utc_day(timestamp) == day:
                total += max(0.0, cost)
        return total

    def remaining_cap(self, *, now: float | None = None) -> float:
        return max(0.0, self.daily_cap_usd - self.spent_today(now=now))

    def has_consent(
        self, session_id: str, *, now: float | None = None, workspace_id: str | None = None
    ) -> bool:
        record = self._consents.get(self._consent_key(session_id, workspace_id))
        if record is None:
            return False
        try:
            expires_at = float(record.get("expires_at", 0.0))
        except (TypeError, ValueError):
            return False
        return expires_at > self._now(now)

    def consent(
        self, session_id: str, *, now: float | None = None, workspace_id: str | None = None
    ) -> Consent | None:
        record = self._consents.get(self._consent_key(session_id, workspace_id))
        if record is None:
            return None
        if not self.has_consent(session_id, now=now, workspace_id=workspace_id):
            return None
        return Consent(
            session_id=session_id,
            granted_at=float(record.get("granted_at", 0.0)),
            expires_at=float(record.get("expires_at", 0.0)),
            cap_usd=float(record.get("cap_usd", 0.0)),
        )

    def grant_consent(
        self,
        session_id: str,
        *,
        now: float | None = None,
        ttl_seconds: float | None = None,
        cap_usd: float | None = None,
        workspace_id: str | None = None,
    ) -> Consent:
        if self.mode == GateMode.FREE_ONLY:
            raise ModeChangeError("paid consent is not available in free_only mode")
        if not session_id.strip():
            raise GateError("session_id is required for consent")
        current = self._now(now)
        ttl = self.consent_ttl_seconds if ttl_seconds is None else max(1.0, float(ttl_seconds))
        cap = self.daily_cap_usd if cap_usd is None else max(0.0, float(cap_usd))
        record = {
            "granted_at": current,
            "expires_at": current + ttl,
            "cap_usd": cap,
        }
        self._consents[self._consent_key(session_id, workspace_id)] = record
        self._save()
        return Consent(session_id, current, current + ttl, cap)

    def revoke_consent(self, session_id: str, *, workspace_id: str | None = None) -> bool:
        key = self._consent_key(session_id, workspace_id)
        if key in self._consents:
            del self._consents[key]
            self._save()
            return True
        return False

    def decide(
        self,
        estimate: CostEstimate,
        *,
        session_id: str | None = None,
        now: float | None = None,
        workspace_id: str | None = None,
    ) -> GateDecision:
        remaining = self.remaining_cap(now=now)
        if not estimate.paid:
            return GateDecision(True, "free model", False, self.mode, remaining)
        if self.mode == GateMode.FREE_ONLY:
            return GateDecision(False, "free_only blocks paid model", False, self.mode, remaining)
        needs_consent = self.mode == GateMode.ASK_BEFORE_PAID
        if needs_consent and (
            session_id is None
            or not self.has_consent(session_id, now=now, workspace_id=workspace_id)
        ):
            return GateDecision(
                False, "paid consent required for this session", True, self.mode, remaining
            )
        if estimate.cost_usd > remaining + _EPSILON:
            return GateDecision(
                False,
                f"daily paid cap exhausted (spent {self.spent_today(now=now):.4f})",
                False,
                self.mode,
                remaining,
            )
        return GateDecision(True, "paid model allowed", False, self.mode, remaining)

    def record_spend(
        self,
        estimate: CostEstimate,
        *,
        session_id: str | None = None,
        now: float | None = None,
    ) -> float:
        current = self._now(now)
        if estimate.paid and estimate.cost_usd > self.remaining_cap(now=current) + _EPSILON:
            raise CapExceeded(
                f"spend {estimate.cost_usd:.4f} exceeds remaining cap "
                f"{self.remaining_cap(now=current):.4f}"
            )
        if estimate.paid and estimate.cost_usd > 0:
            self._spend.append(
                {
                    "timestamp": current,
                    "provider": estimate.provider,
                    "model": estimate.model,
                    "cost_usd": estimate.cost_usd,
                    "session_id": session_id,
                }
            )
            self._save()
        return estimate.cost_usd

    def begin_run(self) -> None:
        self._run_active = True

    def end_run(self) -> None:
        self._run_active = False

    def set_mode(self, mode: GateMode | str, *, run_active: bool | None = None) -> GateMode:
        new_mode = GateMode(mode)
        active = self._run_active if run_active is None else run_active
        if active and new_mode != self.mode:
            raise ModeChangeError("refusing to change gate mode during an active run")
        self.mode = new_mode
        self._save()
        return self.mode

    def set_daily_cap(self, cap_usd: float, *, run_active: bool | None = None) -> float:
        active = self._run_active if run_active is None else run_active
        value = max(0.0, float(cap_usd))
        if active and value < self.spent_today():
            raise ModeChangeError("refusing to set a cap below today's spend during an active run")
        self.daily_cap_usd = value
        self._save()
        return self.daily_cap_usd

    def snapshot(
        self, *, now: float | None = None, workspace_id: str | None = None
    ) -> dict[str, Any]:
        current = self._now(now)
        prefix = f"{workspace_id}::" if workspace_id is not None else None
        consent_keys = [key for key in self._consents if prefix is None or key.startswith(prefix)]
        consents: list[dict[str, object]] = []
        for key in consent_keys:
            if "::" in key:
                key_workspace, session_id = key.split("::", 1)
                consent = self.consent(session_id, now=current, workspace_id=key_workspace)
            else:
                consent = self.consent(key, now=current)
            if consent is not None:
                consents.append(consent.as_dict())
        return {
            "mode": self.mode.value,
            "daily_cap_usd": self.daily_cap_usd,
            "spent_today_usd": round(self.spent_today(now=current), 6),
            "remaining_cap_usd": round(self.remaining_cap(now=current), 6),
            "consent_ttl_seconds": self.consent_ttl_seconds,
            "run_active": self._run_active,
            "consents": consents,
        }
