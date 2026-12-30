from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

from ops.agents.approvals import ApprovalStore
from ops.agents.base import AgentEvent, EventBus
from ops.agents.coding import CodingStepRunner
from ops.agents.events import AgentEventStore
from ops.agents.executor import ModelStepRunner
from ops.agents.model import ProviderTarget, ResilientModelCall
from ops.agents.orchestrator import Orchestrator, VerificationOutcome
from ops.agents.permissions import DEFAULT_POLICY, AgentMode, PermissionPolicy
from ops.agents.planner import PlannerAgent
from ops.agents.researcher import ResearcherAgent
from ops.agents.reviewer import ReviewerAgent
from ops.agents.workspace_history import WorkspaceHistoryStore
from ops.auth.service import AuthStore
from ops.catalog.store import CatalogStore
from ops.config import AppConfig, default_config, load_config, merge_config
from ops.context.builder import ContextBuilder
from ops.data.ownership import owner_values
from ops.gate.cost_gate import CostGate, GateMode, ModeChangeError
from ops.gate.privacy import PrivacyGate
from ops.gateway.idempotency import IdempotencyStore
from ops.gateway.rate_limit import RateLimiter, RateLimitRule
from ops.gateway.studio_store import StudioStore
from ops.handoff.checkpoint import CheckpointStore
from ops.hub.store import DataHubStore
from ops.index.retrieve import IndexStore
from ops.memory.files import MemoryAgent, MemoryStore
from ops.memory.project import ProjectMemoryStore
from ops.optimizer.store import EvaluationStore
from ops.project.service import ProjectService
from ops.project.store import ProjectStore
from ops.providers.registry import ProviderRegistry
from ops.quota.limits import LimitRegistry
from ops.quota.store import QuotaStore
from ops.quota.tracker import QuotaTracker
from ops.router.bandit import ThompsonBandit
from ops.router.explain import DecisionLog
from ops.router.lab import RouterLab
from ops.router.predict import SuccessPredictor
from ops.router.priors import Priors
from ops.router.resilience import CircuitBreaker
from ops.secrets.store import SecretStore
from ops.tasks.api import TaskService
from ops.telemetry.logging import StructuredLogger
from ops.uploads.extract import UploadManager
from ops.vars.manager import VariableManager
from ops.verifier.runner import Verifier
from ops.workflows.store import WorkflowStore

StudioControlKey = tuple[str, str]
AgentRunKey = tuple[str, str]


def studio_control_key(workspace_id: str | None, session_id: str) -> StudioControlKey:
    """Scope Studio session controls to a workspace."""

    return (workspace_id or "", session_id)


def agent_run_key(workspace_id: str | None, session_id: str) -> AgentRunKey:
    """Scope in-memory agent runs to a workspace."""

    return (workspace_id or "", session_id)


def studio_consent_key(workspace_id: str | None, session_id: str) -> str:
    """Scope paid-consent records to a workspace."""

    return f"{workspace_id or ''}::{session_id}"


class GatewayState:
    def __init__(
        self,
        config: AppConfig,
        *,
        secrets: SecretStore | None = None,
        registry: ProviderRegistry | None = None,
        catalog: CatalogStore | None = None,
        tracker: QuotaTracker | None = None,
        logger: StructuredLogger | None = None,
        limits: LimitRegistry | None = None,
        uploads: UploadManager | None = None,
        index: IndexStore | None = None,
        tasks: TaskService | None = None,
        bandit: ThompsonBandit | None = None,
        predictor: SuccessPredictor | None = None,
        verifier: Verifier | None = None,
        auth: AuthStore | None = None,
        breaker: CircuitBreaker | None = None,
        lab: RouterLab | None = None,
        sleeper: Callable[[float], Awaitable[None]] | None = None,
    ) -> None:
        self.config = config
        self.privacy = PrivacyGate.from_config(config)
        self.permission_policy: PermissionPolicy = DEFAULT_POLICY
        self.cost_gate = CostGate.from_config(config, store_path=config.storage.gate)
        self.secrets = secrets or SecretStore(config.storage.secret_store)
        self.catalog = catalog or CatalogStore(config.storage.sqlite)
        self.quota_store = QuotaStore(config.storage.sqlite)
        self.data_hub = DataHubStore(config.storage.data_hub)
        self.decisions = DecisionLog(config.storage.explain_log)
        self.evaluation_store = EvaluationStore(config.storage.sqlite)
        self.router_lab = lab or RouterLab(config.storage.router_lab)
        self.breaker = breaker or CircuitBreaker(
            failure_threshold=config.router.circuit_failure_threshold,
            cooldown_seconds=config.router.circuit_cooldown_seconds,
        )
        self.sleeper: Callable[[float], Awaitable[None]] = sleeper or asyncio.sleep
        self.limits = limits or self._load_limits()
        self.tracker = tracker or QuotaTracker(self.limits, self.quota_store)
        self.priors = Priors.load(config.storage.priors)
        self.registry = registry or ProviderRegistry(config, self.secrets)
        self.logger = logger or StructuredLogger()
        self.rate_limiter = RateLimiter(
            backend=config.rate_limit.backend,
            redis_url=config.rate_limit.redis_url,
            prefix=config.rate_limit.redis_prefix,
            fail_open=config.rate_limit.fail_open,
        )
        self.bandit = bandit or ThompsonBandit.load(
            config.storage.bandit_stats, config.router, seed=7, priors=self.priors
        )
        self.success_predictor = predictor or SuccessPredictor.load(config.storage.success_model)
        self.verifier = verifier or Verifier(
            config.verifier,
            logger=lambda event, **fields: self.logger.info(event, **fields),
        )
        self.uploads = uploads or UploadManager(config)
        self.index = index or IndexStore(config.storage.index, config.index)
        self.memory_store = MemoryStore(
            config.storage.memory,
            max_file_chars=config.memory.max_file_chars,
        )
        sqlite_storage = str(config.storage.sqlite)
        if sqlite_storage and not sqlite_storage.startswith(":"):
            project_memory_path = Path(sqlite_storage).with_name("project_memory.db")
        else:
            project_memory_path = Path(config.storage.memory) / "project_memory.db"
        self.project_memory = ProjectMemoryStore(
            project_memory_path,
            max_items=config.memory.max_history_items,
            max_content_chars=config.memory.max_file_chars,
        )
        workflows_path = (
            Path(sqlite_storage).with_name("workflows.db")
            if sqlite_storage and not sqlite_storage.startswith(":")
            else Path(config.storage.memory) / "workflows.db"
        )
        self.workflows = WorkflowStore(
            workflows_path,
            max_tasks=config.workflows.max_tasks,
            max_citations=config.workflows.max_citations,
            max_gates=config.workflows.max_gates,
        )
        self.context = ContextBuilder(config, self.index, memory=self.project_memory)
        self.variables = VariableManager(config, secrets=self.secrets)
        self.tasks = tasks or TaskService(
            config,
            secrets=self.secrets,
            uploads=self.uploads,
            index=self.index,
            builder=self.context,
        )
        self.checkpoints = CheckpointStore(
            config.storage.sqlite,
            config.storage.checkpoints,
            max_patch_bytes=config.handoff.max_patch_bytes,
        )
        self.approvals = ApprovalStore(config.storage.sqlite)
        self.agent_events = AgentEventStore(config.storage.sqlite)
        self.workspace_history = WorkspaceHistoryStore(config.storage.sqlite)
        self.researcher = ResearcherAgent(
            config.research,
            cache_file=config.storage.research_cache,
        )
        self.agent_runs: dict[AgentRunKey, Orchestrator] = {}
        self.auth = auth or AuthStore(
            config.storage.auth,
            iterations=config.auth.pbkdf2_iterations,
            max_failures=config.auth.max_failures,
            failure_window_seconds=config.auth.failure_window_seconds,
            lockout_seconds=config.auth.lockout_seconds,
            min_password_length=config.auth.min_password_length,
        )
        self.idempotency = IdempotencyStore(config.storage.sqlite)
        self.studio_store = StudioStore(config.storage.sqlite)
        self.project_store = ProjectStore(config.storage.sqlite)
        self.projects = ProjectService(
            config,
            tasks=self.tasks,
            store=self.project_store,
            memory=self.project_memory,
            workflows=self.workflows,
            auth=self.auth,
        )
        self.studio_controls: dict[StudioControlKey, dict[str, Any]] = (
            self.studio_store.load_controls()
        )
        self.studio_actions: list[dict[str, Any]] = self.studio_store.load_actions()
        self._closed = False
        self._restore_studio_settings()

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        for store in (self.tasks, self.project_memory, self.index, self.workflows):
            close = getattr(store, "close", None)
            if close is not None:
                close()

    def __del__(self) -> None:
        try:
            self.close()
        except Exception:
            pass

    def save_studio_control(
        self,
        workspace_id: str | None,
        session_id: str,
        control: dict[str, Any],
    ) -> None:
        key = studio_control_key(workspace_id, session_id)
        if control:
            self.studio_controls[key] = control
        else:
            self.studio_controls.pop(key, None)
        self.studio_store.save_control(workspace_id or "", session_id, control)

    def record_studio_action(self, event: dict[str, Any]) -> None:
        self.studio_actions.append(event)
        self.studio_store.record_action(event)

    def _restore_studio_settings(self) -> None:
        settings = self.auth.settings()
        mode_value = settings.get("mode")
        if isinstance(mode_value, str):
            try:
                mode = GateMode(mode_value)
            except ValueError:
                mode = None
            if mode is not None:
                self.cost_gate.set_mode(mode, run_active=False)
                self.config.mode.free_only = mode == GateMode.FREE_ONLY
                self.config.mode.require_paid_consent = mode == GateMode.ASK_BEFORE_PAID
        cap = settings.get("daily_cap_usd")
        if isinstance(cap, (int, float)) and not isinstance(cap, bool):
            try:
                self.cost_gate.set_daily_cap(float(cap), run_active=False)
                self.config.mode.daily_paid_cap_usd = float(cap)
            except ModeChangeError:
                pass
        patterns = settings.get("private_patterns")
        if isinstance(patterns, list) and all(isinstance(item, str) for item in patterns):
            cleaned = [item for item in patterns if item.strip()]
            self.config.privacy.private_patterns = cleaned
            self.privacy.private_patterns = tuple(cleaned)

    def _agent_model(self, name: str, model: str) -> str:
        if "/" in model:
            return model
        provider = self.config.providers.get(name)
        if provider is not None and provider.kind != "mock":
            virtual = {"auto", "strong", "mid", "cheap", "fast", "private"}
            if model in virtual:
                models = list(provider.models)
                if not models:
                    models = [
                        item.id.split("/", 1)[-1]
                        for item in self.catalog.list_models(provider=name)
                        if "embed" not in item.id.lower()
                    ]
                if models:
                    return f"{name}/{models[0]}"
        return f"{name}/{model}"

    def _provider_targets(self, role: str) -> list[ProviderTarget]:
        agents = self.config.agents
        if role == "planner":
            preferred = agents.planner_provider
            model = agents.planner_model
        else:
            preferred = agents.reviewer_provider
            model = agents.reviewer_model
        names = [preferred] if preferred else []
        names.extend(name for name in self.registry.enabled() if name not in names)
        targets: list[ProviderTarget] = []
        for name in names:
            if not name:
                continue
            provider = self.config.providers.get(name)
            if provider is None or not provider.enabled:
                continue
            targets.append(ProviderTarget(name, self._agent_model(name, model)))
        return targets

    def build_orchestrator(
        self,
        *,
        step_runner: CodingStepRunner | ModelStepRunner | None = None,
        with_verifier: bool = True,
        workspace_id: str | None = None,
        user_id: str | None = None,
        mode: AgentMode | str = AgentMode.BUILD,
        policy: PermissionPolicy | None = None,
    ) -> Orchestrator:
        planner_targets = self._provider_targets("planner")
        planner_call = (
            ResilientModelCall(
                planner_targets,
                self.registry.get,
                max_retries=self.config.router.max_retries,
                backoff_base_seconds=self.config.router.retry_backoff_seconds,
                backoff_max_seconds=self.config.router.retry_backoff_max_seconds,
                sleeper=self.sleeper,
            )
            if planner_targets
            else None
        )
        reviewer_targets = self._provider_targets("reviewer")
        author = self.config.agents.author_provider or (
            reviewer_targets[0].provider if reviewer_targets else None
        )
        if len(reviewer_targets) > 1 and reviewer_targets[0].provider == author:
            reviewer_targets = reviewer_targets[1:]
        review_provider = reviewer_targets[0].provider if reviewer_targets else None
        if review_provider == author:
            review_provider = None
        reviewer_call = (
            ResilientModelCall(
                reviewer_targets,
                self.registry.get,
                max_retries=self.config.router.max_retries,
                backoff_base_seconds=self.config.router.retry_backoff_seconds,
                backoff_max_seconds=self.config.router.retry_backoff_max_seconds,
                sleeper=self.sleeper,
            )
            if reviewer_targets
            else None
        )
        runner = step_runner or CodingStepRunner(planner_call, staged=True)
        planner = PlannerAgent(
            call=planner_call,
            max_steps=self.config.agents.planner_max_steps,
            risky_keywords=self.config.agents.risky_keywords,
        )
        reviewer = ReviewerAgent(
            call=reviewer_call,
            author_provider=author,
            review_provider=review_provider,
            risky_keywords=self.config.agents.risky_keywords,
            require_diff_review=self.config.agents.require_diff_review,
        )
        verifier = self._agent_verifier if with_verifier else None
        owner = owner_values(user_id, workspace_id)
        events = EventBus()

        def persist_event(event: AgentEvent) -> None:
            try:
                self.agent_events.record(
                    event,
                    workspace_id=str(owner["workspace_id"]),
                    user_id=str(owner["user_id"]),
                )
            except Exception as exc:
                self.logger.warning("agent_event_persist_failed", error=type(exc).__name__)

        events.subscribe(persist_event)
        return Orchestrator(
            self.config,
            planner=planner,
            reviewer=reviewer,
            memory=MemoryAgent(self.memory_store),
            checkpoints=self.checkpoints,
            approvals=self.approvals,
            workspace_history=self.workspace_history,
            events=events,
            step_runner=runner,
            verifier=verifier,
            mode=mode,
            policy=policy or self.permission_policy,
        )

    async def _agent_verifier(self, root: Path) -> VerificationOutcome:
        import asyncio

        report = await asyncio.to_thread(
            self.verifier.verify_project,
            root,
            checks=self.config.verifier.default_checks,
        )
        payload = report.as_dict()
        checks = payload.get("results", [])
        failing = [str(item.get("check", "check")) for item in checks if not item.get("passed")]
        return VerificationOutcome(
            passed=bool(payload.get("passed")),
            summary=str(payload.get("summary", "")),
            failing_tests=failing,
            data={"checks": checks, "skipped": bool(payload.get("skipped"))},
        )

    def _load_limits(self) -> LimitRegistry:
        path = Path(self.config.quota.limits_file)
        if not path.exists():
            fallback = Path("limits.yaml.example")
            if fallback.exists():
                path = fallback
        return LimitRegistry.from_yaml(path)

    def rate_limit_rule(self, bucket: str) -> RateLimitRule | None:
        cfg = self.config.rate_limit
        if not cfg.enabled:
            return None
        rules = {
            "auth": RateLimitRule("auth", cfg.auth_limit, cfg.auth_window_seconds),
            "auth_sensitive": RateLimitRule(
                "auth_sensitive", cfg.auth_sensitive_limit, cfg.auth_sensitive_window_seconds
            ),
            "workflow_write": RateLimitRule(
                "workflow_write", cfg.workflow_write_limit, cfg.workflow_write_window_seconds
            ),
            "workflow_read": RateLimitRule(
                "workflow_read", cfg.api_read_limit, cfg.api_read_window_seconds
            ),
            "memory_write": RateLimitRule(
                "memory_write", cfg.memory_write_limit, cfg.memory_write_window_seconds
            ),
            "memory_read": RateLimitRule(
                "memory_read", cfg.api_read_limit, cfg.api_read_window_seconds
            ),
            "provider": RateLimitRule("provider", cfg.provider_limit, cfg.provider_window_seconds),
            "workspace_write": RateLimitRule(
                "workspace_write", cfg.workspace_write_limit, cfg.workspace_write_window_seconds
            ),
            "workspace_read": RateLimitRule(
                "workspace_read", cfg.api_read_limit, cfg.api_read_window_seconds
            ),
            "api_write": RateLimitRule(
                "api_write", cfg.api_write_limit, cfg.api_write_window_seconds
            ),
            "api_read": RateLimitRule("api_read", cfg.api_read_limit, cfg.api_read_window_seconds),
        }
        return rules.get(bucket)


def build_state(config_path: str | Path | None = None, *, mock: bool = False) -> GatewayState:
    if config_path:
        config = load_config(config_path)
        if mock:
            config = merge_config(config, {"providers": {"mock": {"enabled": True}}})
    else:
        config = default_config(mock=mock)
    return GatewayState(config)
