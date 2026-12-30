"""Agent protocol, permissions, budgets, events, and shared result types."""

from __future__ import annotations

import asyncio
import threading
import time
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path
from typing import Any, Protocol


class Permission(StrEnum):
    READ_FILES = "read_files"
    WRITE_FILES = "write_files"
    RUN_COMMANDS = "run_commands"
    CALL_WEB = "call_web"
    CALL_MODEL = "call_model"


@dataclass(frozen=True)
class PermissionSet:
    allowed: frozenset[Permission] = frozenset()

    def can(self, permission: Permission) -> bool:
        return permission in self.allowed

    def require(self, permission: Permission) -> None:
        if not self.can(permission):
            raise AgentPermissionError(f"permission denied: {permission.value}")

    @classmethod
    def of(cls, *permissions: Permission) -> PermissionSet:
        return cls(allowed=frozenset(permissions))


class AgentPermissionError(PermissionError):
    pass


class CancellationError(RuntimeError):
    pass


class CancellationToken:
    def __init__(self) -> None:
        self._event = threading.Event()

    def cancel(self) -> None:
        self._event.set()

    def reset(self) -> None:
        self._event.clear()

    @property
    def cancelled(self) -> bool:
        return self._event.is_set()

    def raise_if_cancelled(self) -> None:
        if self.cancelled:
            raise CancellationError("agent run cancelled")


@dataclass
class AgentBudget:
    max_tokens: int
    max_seconds: float
    max_retries: int
    tokens_used: int = 0
    retries: int = 0
    started_at: float = field(default_factory=time.monotonic)

    def add_tokens(self, tokens: int) -> None:
        self.tokens_used += max(0, tokens)

    def add_retry(self) -> None:
        self.retries += 1

    @property
    def elapsed_seconds(self) -> float:
        return time.monotonic() - self.started_at

    @property
    def tokens_remaining(self) -> int:
        return max(0, self.max_tokens - self.tokens_used)

    @property
    def seconds_remaining(self) -> float:
        return max(0.0, self.max_seconds - self.elapsed_seconds)

    @property
    def exhausted(self) -> bool:
        return self.tokens_remaining <= 0 or self.seconds_remaining <= 0.0

    def ensure_available(self) -> None:
        if self.exhausted:
            raise AgentBudgetError("agent budget exhausted")


class AgentBudgetError(RuntimeError):
    pass


class EventKind(StrEnum):
    RUN_STARTED = "run_started"
    STATE_CHANGED = "state_changed"
    PLAN_READY = "plan_ready"
    STEP_STARTED = "step_started"
    STEP_FINISHED = "step_finished"
    CHECKPOINT_SAVED = "checkpoint_saved"
    REVIEW_FINISHED = "review_finished"
    APPROVAL_REQUESTED = "approval_requested"
    APPROVAL_APPLIED = "approval_applied"
    ESCALATED = "escalated"
    RUN_FINISHED = "run_finished"
    RUN_BLOCKED = "run_blocked"
    MONITOR_REPORT = "monitor_report"
    WORKSPACE_ROLLBACK = "workspace_rollback"
    CHECKPOINT_REWOUND = "checkpoint_rewound"


@dataclass(frozen=True)
class AgentEvent:
    kind: str
    agent: str
    session_id: str
    step_index: int
    message: str
    data: Mapping[str, Any] = field(default_factory=dict)

    def as_dict(self) -> dict[str, Any]:
        return {
            "kind": self.kind,
            "agent": self.agent,
            "session_id": self.session_id,
            "step_index": self.step_index,
            "message": self.message,
            "data": dict(self.data),
        }


EventListener = Callable[[AgentEvent], None]


class EventBus:
    def __init__(self) -> None:
        self._listeners: list[EventListener] = []
        self._history: list[AgentEvent] = []

    def subscribe(self, listener: EventListener) -> None:
        self._listeners.append(listener)

    def emit(
        self,
        kind: str,
        *,
        agent: str,
        session_id: str,
        step_index: int = 0,
        message: str = "",
        data: Mapping[str, Any] | None = None,
    ) -> AgentEvent:
        event = AgentEvent(
            kind=str(kind),
            agent=agent,
            session_id=session_id,
            step_index=step_index,
            message=message,
            data=dict(data or {}),
        )
        self._history.append(event)
        for listener in list(self._listeners):
            listener(event)
        return event

    def history(self, *, session_id: str | None = None, limit: int = 200) -> list[dict[str, Any]]:
        events = self._history
        if session_id is not None:
            events = [event for event in events if event.session_id == session_id]
        return [event.as_dict() for event in events[-max(1, limit) :]]


@dataclass(frozen=True)
class AgentPrompt:
    system: str
    user: str


@dataclass(frozen=True)
class ModelAnswer:
    text: str
    provider: str = "unknown"
    model: str = "unknown"
    tokens: int = 0


ModelCall = Callable[[AgentPrompt], Awaitable[ModelAnswer]]


@dataclass
class AgentContext:
    session_id: str
    task: str
    project_root: Path
    permissions: PermissionSet
    budget: AgentBudget
    cancellation: CancellationToken
    step_index: int = 0
    summary: str = ""
    files_touched: list[str] = field(default_factory=list)
    tool_outputs: list[str] = field(default_factory=list)
    pinned: list[str] = field(default_factory=list)
    history: list[dict[str, Any]] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)

    def require(self, permission: Permission) -> None:
        self.permissions.require(permission)
        self.cancellation.raise_if_cancelled()

    def child(
        self, *, permissions: PermissionSet, budget: AgentBudget | None = None
    ) -> AgentContext:
        return AgentContext(
            session_id=self.session_id,
            task=self.task,
            project_root=self.project_root,
            permissions=permissions,
            budget=budget or AgentBudget(4096, 30.0, 0),
            cancellation=self.cancellation,
            step_index=self.step_index,
            summary=self.summary,
            files_touched=list(self.files_touched),
            tool_outputs=list(self.tool_outputs),
            pinned=list(self.pinned),
            history=list(self.history),
            metadata=dict(self.metadata),
        )


@dataclass(frozen=True)
class AgentFinding:
    severity: str
    category: str
    message: str
    location: str = ""

    def as_dict(self) -> dict[str, Any]:
        return {
            "severity": self.severity,
            "category": self.category,
            "message": self.message,
            "location": self.location,
        }


@dataclass
class AgentResult:
    agent: str
    success: bool
    summary: str
    data: dict[str, Any] = field(default_factory=dict)
    findings: list[AgentFinding] = field(default_factory=list)
    tokens_used: int = 0
    elapsed_ms: float = 0.0
    blocked: bool = False
    next_action: str | None = None

    @property
    def high_severity(self) -> list[AgentFinding]:
        return [finding for finding in self.findings if finding.severity == "high"]


class Agent(Protocol):
    @property
    def name(self) -> str: ...

    @property
    def permissions(self) -> PermissionSet: ...

    async def run(self, ctx: AgentContext) -> AgentResult: ...


async def checked_model_call(
    call: ModelCall,
    prompt: AgentPrompt,
    *,
    ctx: AgentContext,
    retries: int = 0,
) -> tuple[ModelAnswer, list[str]]:
    """Call a model with retry accounting, without exposing secrets."""
    attempts: list[str] = []
    last_error: Exception | None = None
    for _attempt in range(retries + 1):
        ctx.cancellation.raise_if_cancelled()
        ctx.budget.ensure_available()
        try:
            answer = await asyncio.wait_for(call(prompt), timeout=ctx.budget.seconds_remaining)
        except (CancellationError, AgentBudgetError):
            raise
        except TimeoutError as exc:
            last_error = exc
            attempts.append("timeout")
            ctx.budget.add_retry()
            continue
        except Exception as exc:  # provider errors are retried by the caller's policy
            last_error = exc
            attempts.append(type(exc).__name__)
            ctx.budget.add_retry()
            continue
        ctx.budget.add_tokens(answer.tokens)
        ctx.budget.ensure_available()
        return answer, attempts
    raise AgentBudgetError(f"model call failed after {len(attempts)} attempts: {last_error}")
