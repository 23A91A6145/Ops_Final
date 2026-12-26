from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from ops.providers.urls import validate_base_url


class ConfigError(ValueError):
    pass


class ServerConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    host: str = "127.0.0.1"
    port: int = Field(default=8787, ge=1, le=65535)
    password: str | None = None
    allowed_hosts: list[str] = Field(default_factory=list)

    @field_validator("host")
    @classmethod
    def host_not_empty(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("host must not be empty")
        return value


class AuthConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    enabled: bool = True
    cookie_name: str = "ops_session"
    session_ttl_seconds: float = Field(default=12 * 3600.0, gt=0.0)
    secure_cookies: bool = False
    max_failures: int = Field(default=5, ge=1, le=50)
    failure_window_seconds: float = Field(default=15 * 60.0, gt=0.0)
    lockout_seconds: float = Field(default=15 * 60.0, gt=0.0)
    pbkdf2_iterations: int = Field(default=600_000, ge=1000)
    min_password_length: int = Field(default=10, ge=8, le=256)
    verification_ttl_seconds: float = Field(default=24 * 3600.0, gt=0.0)
    reset_ttl_seconds: float = Field(default=3600.0, gt=0.0)
    local_token_delivery: bool = False
    require_session_for_chat: bool = True


class StudioConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    enabled: bool = True
    event_interval_seconds: float = Field(default=1.0, gt=0.0, le=30.0)
    max_decisions: int = Field(default=20, ge=1, le=200)
    max_events: int = Field(default=200, ge=1, le=1000)


class ServiceConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    pid_file: str = ".ops/ops.pid"
    log_file: str = ".ops/logs/gateway.log"
    log_max_bytes: int = Field(default=5 * 1024 * 1024, gt=0)
    log_backups: int = Field(default=3, ge=0, le=20)
    start_timeout_seconds: float = Field(default=20.0, gt=0.0)
    stop_timeout_seconds: float = Field(default=10.0, gt=0.0)
    health_timeout_seconds: float = Field(default=2.0, gt=0.0)


class ModeConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    free_only: bool = True
    local_only: bool = False
    require_paid_consent: bool = True
    daily_paid_cap_usd: float = Field(default=0.0, ge=0.0)
    paid_consent_ttl_seconds: float = Field(default=3600.0, gt=0.0)


class PrivacyConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    allow_feedback_models: bool = False
    redact_prompts: bool = True
    training_notes_file: str = "provider_training.yaml"
    banner_on_free: bool = True
    private_patterns: list[str] = Field(
        default_factory=lambda: [
            ".ops/**",
            ".git/**",
            "**/.git/**",
            ".env",
            ".env.*",
            "**/.env",
            "**/.env.*",
            "secrets/**",
            "**/secrets/**",
            "keys/**",
            "**/keys/**",
            "*.enc",
            "*.pem",
            "*.key",
        ]
    )


class PlannerConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    max_steps: int = Field(default=6, ge=1, le=32)
    safety_multiplier: float = Field(default=1.5, ge=1.0, le=5.0)
    tokens_per_file_kib: float = Field(default=8.0, gt=0.0)
    base_step_seconds: float = Field(default=30.0, gt=0.0)
    seconds_per_1k_tokens: float = Field(default=6.0, ge=0.0)
    p90_spread: float = Field(default=1.6, ge=1.0)
    drift_threshold: float = Field(default=1.5, ge=1.0)
    drift_widen: float = Field(default=1.3, ge=1.0)


class ForecastConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    alpha: float = Field(default=0.3, gt=0.0, le=1.0)
    min_samples: int = Field(default=3, ge=1)
    prior_rate_per_hour: float = Field(default=1.0, gt=0.0)
    horizon_hours: float = Field(default=24.0, gt=0.0)
    p90_rate_factor: float = Field(default=0.65, gt=0.0, le=1.0)
    bin_count: int = Field(default=10, ge=2, le=50)


class ReportConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    default_days: int = Field(default=7, ge=1, le=365)
    baseline_model: str = "counterfactual-strong"
    baseline_price_in_usd_per_1k: float = Field(default=0.0, ge=0.0)
    baseline_price_out_usd_per_1k: float = Field(default=0.0, ge=0.0)
    seconds_saved_per_switch: float = Field(default=45.0, ge=0.0)


class QuotaConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    limits_file: str = "limits.yaml"
    refresh_minutes: int = Field(default=5, ge=1, le=1440)
    fail_closed: bool = True


class UploadsConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    max_file_bytes: int = Field(default=25 * 1024 * 1024, gt=0)
    max_archive_bytes: int = Field(default=100 * 1024 * 1024, gt=0)
    max_extracted_bytes: int = Field(default=250 * 1024 * 1024, gt=0)
    max_files: int = Field(default=2000, gt=0)
    max_compression_ratio: float = Field(default=100.0, gt=1.0)
    max_text_chars: int = Field(default=1_000_000, gt=0)
    nested_archive_depth: int = Field(default=1, ge=1)
    allowed_extensions: list[str] = Field(
        default_factory=lambda: [
            ".txt",
            ".md",
            ".markdown",
            ".csv",
            ".json",
            ".yaml",
            ".yml",
            ".toml",
            ".py",
            ".js",
            ".jsx",
            ".ts",
            ".tsx",
            ".go",
            ".rs",
            ".java",
            ".c",
            ".cpp",
            ".h",
            ".sql",
            ".sh",
            ".pdf",
            ".docx",
            ".zip",
            ".tar",
            ".gz",
            ".tgz",
        ]
    )


class IndexConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    enabled: bool = True
    use_embeddings: bool = False
    max_file_bytes: int = Field(default=2 * 1024 * 1024, gt=0)
    chunk_size: int = Field(default=3000, gt=0)
    chunk_overlap: int = Field(default=200, ge=0)
    top_k: int = Field(default=8, gt=0)
    context_tokens: int = Field(default=4096, gt=0)
    output_reserve_tokens: int = Field(default=768, ge=0)
    exclude_globs: list[str] = Field(
        default_factory=lambda: [
            ".ops/**",
            ".git/**",
            "**/.git/**",
            ".env",
            ".env.*",
            "**/.env",
            "**/.env.*",
            "secrets/**",
            "**/secrets/**",
            "keys/**",
            "**/keys/**",
            "*.enc",
            "*.pem",
            "*.key",
            "node_modules/**",
            "**/node_modules/**",
            ".venv/**",
            "**/.venv/**",
        ]
    )


class TasksConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    workspace_root: str = "."
    max_task_text_chars: int = Field(default=20_000, gt=0)


class StorageConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    sqlite: str = ".ops/ops.db"
    checkpoints: str = ".ops/checkpoints"
    secret_store: str = ".ops/keys"
    metadata_file: str = ".ops/keys/keystore.index"
    data_hub: str = ".ops/data_hub.db"
    priors: str = ".ops/priors.yaml"
    explain_log: str = ".ops/explain.jsonl"
    router_lab: str = ".ops/router_lab.jsonl"
    bandit_stats: str = ".ops/bandit_stats.json"
    success_model: str = ".ops/success_model.json"
    verification_log: str = ".ops/verification.jsonl"
    eval_reports: str = ".ops/eval"
    collector_log: str = ".ops/logs/collector.jsonl"
    variables: str = ".ops/variables.yaml"
    uploads: str = ".ops/uploads"
    index: str = ".ops/index.sqlite"
    memory: str = ".ops/memory"
    research_cache: str = ".ops/research_cache.json"
    gate: str = ".ops/gate.json"
    forecast_history: str = ".ops/forecast_history.jsonl"
    reports: str = ".ops/reports"
    auth: str = ".ops/auth.db"
    update_cache: str = ".ops/update.json"


class RouterConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    priors_enabled: bool = False
    half_life_days: float = 60.0
    min_distinct_sources: int = 2
    min_tasks: int = 30
    max_score_effect: float = Field(default=0.05, ge=0.0, le=0.25)
    tie_epsilon: float = Field(default=0.05, ge=0.0, le=0.5)
    prior: float = Field(default=0.2, ge=0.0)
    fit: float = Field(default=0.3, ge=0.0)
    quota: float = Field(default=0.2, ge=0.0)
    latency: float = Field(default=0.1, ge=0.0)
    cost: float = Field(default=0.1, ge=0.0)
    preference: float = Field(default=0.1, ge=0.0)
    expiry: float = Field(default=0.15, ge=0.0)
    explore: float = Field(default=0.1, ge=0.0)
    bandit_prior_strength: float = Field(default=10.0, ge=0.0)
    default_success: float = Field(default=0.5, ge=0.0, le=1.0)
    latency_reference_ms: float = Field(default=2000.0, gt=0.0)
    unknown_context_fail_closed: bool = False
    classifier_embeddings_enabled: bool = True
    classifier_min_confidence: float = Field(default=0.35, ge=0.0, le=1.0)
    classifier_rule_confidence: float = Field(default=0.65, ge=0.0, le=1.0)
    classifier_tool_bonus: float = Field(default=0.15, ge=0.0, le=1.0)
    classifier_margin_tau: float = Field(default=0.2, gt=0.0)
    cascade_enabled: bool = True
    l0_step_types: list[str] = Field(
        default_factory=lambda: [
            "boilerplate",
            "tests",
            "test_fix",
            "docs",
            "documentation",
            "rename",
            "format",
        ]
    )
    low_success_cutoff: float = Field(default=0.45, ge=0.0, le=1.0)
    max_failures: int = Field(default=2, ge=1)
    max_attempts: int = Field(default=4, ge=1)
    max_retries: int = Field(default=2, ge=0, le=5)
    retry_backoff_seconds: float = Field(default=0.25, ge=0.0, le=30.0)
    retry_backoff_max_seconds: float = Field(default=2.0, ge=0.0, le=60.0)
    circuit_failure_threshold: int = Field(default=3, ge=1, le=20)
    circuit_cooldown_seconds: float = Field(default=30.0, ge=0.0, le=3600.0)
    lab_max_models: int = Field(default=4, ge=1, le=8)
    preference_scores: dict[str, float] = Field(default_factory=dict)


class AgentsConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    enabled: bool = True
    max_steps: int = Field(default=8, ge=1, le=32)
    max_tokens: int = Field(default=12_000, gt=0)
    max_seconds: float = Field(default=120.0, gt=0.0)
    max_retries: int = Field(default=2, ge=0, le=5)
    max_review_revisions: int = Field(default=1, ge=0, le=5)
    planner_max_steps: int = Field(default=8, ge=1, le=32)
    planner_provider: str | None = None
    planner_model: str = "strong"
    reviewer_provider: str | None = None
    reviewer_model: str = "mid"
    author_provider: str | None = None
    require_diff_review: bool = True
    risky_keywords: list[str] = Field(
        default_factory=lambda: [
            "auth",
            "password",
            "secret",
            "token",
            "permission",
            "migration",
            "dependency",
            "shell",
            "subprocess",
            "delete",
            "drop table",
            "rm -rf",
        ]
    )


class MemoryConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    enabled: bool = True
    root: str = ".ops/memory"
    max_file_chars: int = Field(default=20_000, gt=0)
    max_history_items: int = Field(default=50, gt=0)


class WorkflowsConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    max_tasks: int = Field(default=200, ge=1, le=1000)
    max_citations: int = Field(default=100, ge=1, le=1000)
    max_gates: int = Field(default=100, ge=1, le=1000)


class ResearchConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    enabled: bool = True
    cache_file: str = ".ops/research_cache.json"
    cache_ttl_hours: float = Field(default=24.0, gt=0.0)
    max_bytes: int = Field(default=200_000, gt=0)
    timeout_seconds: float = Field(default=10.0, gt=0.0)
    min_interval_seconds: float = Field(default=1.0, ge=0.0)
    max_snippets: int = Field(default=5, ge=1)
    snippet_chars: int = Field(default=700, ge=100)
    user_agent: str = "OpsResearcher/0.1 (+https://github.com/ops-local/ops)"
    allowed_domains: list[str] = Field(
        default_factory=lambda: [
            "docs.python.org",
            "packaging.python.org",
            "docs.pytest.org",
            "docs.astral.sh",
            "developer.mozilla.org",
            "nodejs.org",
            "docs.npmjs.com",
            "fastapi.tiangolo.com",
            "docs.pydantic.dev",
            "www.sqlite.org",
            "ai.google.dev",
            "platform.openai.com",
        ]
    )


class HandoffConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    enabled: bool = True
    compaction_trigger_tokens: int = Field(default=6000, gt=0)
    keep_last_turns: int = Field(default=6, ge=1)
    summary_max_chars: int = Field(default=4000, gt=0)
    max_patch_bytes: int = Field(default=500_000, gt=0)


class VerifierConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    enabled: bool = True
    allowed_commands: list[str] = Field(
        default_factory=lambda: ["python", "pytest", "ruff", "npm", "node", "go", "cargo"]
    )
    timeout_seconds: float = Field(default=60.0, gt=0.0)
    max_output_chars: int = Field(default=20_000, gt=0)
    default_checks: list[str] = Field(default_factory=lambda: ["test"])
    sandbox_required: bool = True
    allow_network: bool = False


class CollectorConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    enabled: bool = False
    config_file: str = ".ops/hub_schedule.json"
    domain_delay_seconds: float = Field(default=5.0, ge=0.0)
    burst: int = Field(default=2, ge=1)
    max_workers: int = Field(default=2, ge=1, le=8)
    request_timeout_seconds: float = Field(default=15.0, ge=1.0)
    user_agent: str = "OpsCollector/0.1 (local Ops data hub)"


class TelemetryConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    opt_in: bool = False
    redact_prompts: bool = True


class RateLimitConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    enabled: bool = True
    backend: str = Field(default="memory", pattern="^(memory|redis)$")
    redis_url: str | None = None
    redis_prefix: str = "ops:rl"
    fail_open: bool = False
    trust_x_forwarded_for: bool = False
    auth_limit: int = Field(default=20, ge=1, le=10000)
    auth_window_seconds: float = Field(default=60.0, gt=0.0)
    auth_sensitive_limit: int = Field(default=60, ge=1, le=10000)
    auth_sensitive_window_seconds: float = Field(default=60.0, gt=0.0)
    workflow_write_limit: int = Field(default=120, ge=1, le=100000)
    workflow_write_window_seconds: float = Field(default=60.0, gt=0.0)
    memory_write_limit: int = Field(default=120, ge=1, le=100000)
    memory_write_window_seconds: float = Field(default=60.0, gt=0.0)
    provider_limit: int = Field(default=30, ge=1, le=10000)
    provider_window_seconds: float = Field(default=60.0, gt=0.0)
    workspace_write_limit: int = Field(default=120, ge=1, le=100000)
    workspace_write_window_seconds: float = Field(default=60.0, gt=0.0)
    api_write_limit: int = Field(default=240, ge=1, le=100000)
    api_write_window_seconds: float = Field(default=60.0, gt=0.0)
    api_read_limit: int = Field(default=600, ge=1, le=100000)
    api_read_window_seconds: float = Field(default=60.0, gt=0.0)

    @model_validator(mode="after")
    def validate_backend(self) -> RateLimitConfig:
        if self.backend == "redis" and not (self.redis_url or "").strip():
            raise ValueError("rate_limit.redis_url is required when backend=redis")
        return self


class ProviderConfig(BaseModel):
    model_config = ConfigDict(extra="allow")

    enabled: bool = False
    kind: str = "openai"
    base_url: str | None = None
    api_key_env: str | None = None
    models: list[str] = Field(default_factory=list)
    free: bool = False
    feedback_possible: bool = False
    tools: bool = True
    stream: bool = True
    structured_output: bool = False
    vision: bool = False
    embeddings: bool = False
    reasoning: bool = False
    context_window: int | None = None
    quality: float = Field(default=0.5, ge=0.0, le=1.0)
    latency_ms: float = Field(default=500.0, ge=0.0)
    timeout_seconds: float = Field(default=30.0, ge=1.0, le=600.0)
    source_url: str | None = None
    auth_header: str = "Authorization"
    auth_scheme: str | None = "Bearer"
    chat_path: str = "/chat/completions"
    models_path: str = "/models"
    models_kind: str = "openai"
    embedding_path: str = "/embeddings"
    embedding_model: str | None = None
    embedding_dimensions: int | None = Field(default=None, ge=1, le=16384)
    embedding_batch_size: int = Field(default=64, ge=1, le=512)
    embedding_max_retries: int = Field(default=2, ge=0, le=5)
    embedding_timeout_seconds: float = Field(default=30.0, ge=1.0, le=600.0)

    @model_validator(mode="after")
    def validate_kind_and_url(self) -> ProviderConfig:
        if self.kind not in {
            "openai",
            "mock",
            "native_models",
            "anthropic",
            "gemini",
            "openrouter",
            "groq",
            "ollama",
        }:
            raise ValueError(f"unsupported provider kind: {self.kind}")
        if self.kind != "mock":
            if not self.base_url:
                raise ValueError("base_url is required for network providers")
            try:
                validate_base_url(self.base_url)
            except ValueError as exc:
                raise ValueError(str(exc)) from exc
        return self


class AppConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    version: int = 1
    server: ServerConfig = Field(default_factory=ServerConfig)
    service: ServiceConfig = Field(default_factory=ServiceConfig)
    auth: AuthConfig = Field(default_factory=AuthConfig)
    studio: StudioConfig = Field(default_factory=StudioConfig)
    mode: ModeConfig = Field(default_factory=ModeConfig)
    privacy: PrivacyConfig = Field(default_factory=PrivacyConfig)
    quota: QuotaConfig = Field(default_factory=QuotaConfig)
    providers: dict[str, ProviderConfig] = Field(default_factory=dict)
    storage: StorageConfig = Field(default_factory=StorageConfig)
    router: RouterConfig = Field(default_factory=RouterConfig)
    verifier: VerifierConfig = Field(default_factory=VerifierConfig)
    collector: CollectorConfig = Field(default_factory=CollectorConfig)
    telemetry: TelemetryConfig = Field(default_factory=TelemetryConfig)
    rate_limit: RateLimitConfig = Field(default_factory=RateLimitConfig)
    uploads: UploadsConfig = Field(default_factory=UploadsConfig)
    index: IndexConfig = Field(default_factory=IndexConfig)
    tasks: TasksConfig = Field(default_factory=TasksConfig)
    agents: AgentsConfig = Field(default_factory=AgentsConfig)
    memory: MemoryConfig = Field(default_factory=MemoryConfig)
    workflows: WorkflowsConfig = Field(default_factory=WorkflowsConfig)
    research: ResearchConfig = Field(default_factory=ResearchConfig)
    handoff: HandoffConfig = Field(default_factory=HandoffConfig)
    planner: PlannerConfig = Field(default_factory=PlannerConfig)
    forecast: ForecastConfig = Field(default_factory=ForecastConfig)
    report: ReportConfig = Field(default_factory=ReportConfig)

    @field_validator("version")
    @classmethod
    def version_supported(cls, value: int) -> int:
        if value != 1:
            raise ValueError("only config version 1 is supported")
        return value

    def enabled_providers(self) -> list[str]:
        return sorted(name for name, provider in self.providers.items() if provider.enabled)


def default_config(*, mock: bool = True) -> AppConfig:
    providers: dict[str, ProviderConfig] = {
        "mock": ProviderConfig(enabled=mock, kind="mock", free=True, quality=0.6, latency_ms=0.0),
        "ollama": ProviderConfig(
            enabled=False,
            kind="openai",
            base_url="http://127.0.0.1:11434/v1",
            api_key_env="OLLAMA_API_KEY",
            models=[],
            free=True,
            tools=True,
            context_window=8192,
            source_url="https://docs.ollama.com/api/openai-compatibility.md",
        ),
        "zen": ProviderConfig(
            enabled=False,
            kind="openai",
            base_url="https://opencode.ai/inference/openai/v1",
            api_key_env="OPENCODE_API_KEY",
            models=[],
            free=False,
            feedback_possible=True,
            source_url="https://opencode.ai/docs/console/api/inference",
        ),
        "groq": ProviderConfig(
            enabled=False,
            kind="openai",
            base_url="https://api.groq.com/openai/v1",
            api_key_env="GROQ_API_KEY",
            models=[],
            free=True,
            source_url="https://console.groq.com/docs/rate-limits",
        ),
        "gemini": ProviderConfig(
            enabled=False,
            kind="openai",
            base_url="https://generativelanguage.googleapis.com/v1beta/openai",
            api_key_env="GEMINI_API_KEY",
            models=[],
            models_path="/v1beta/models",
            models_kind="native_models",
            auth_header="x-goog-api-key",
            auth_scheme=None,
            source_url="https://ai.google.dev/gemini-api/docs/rate-limits",
        ),
        "openrouter": ProviderConfig(
            enabled=False,
            kind="openai",
            base_url="https://openrouter.ai/api/v1",
            api_key_env="OPENROUTER_API_KEY",
            models=[],
            free=True,
            source_url="https://openrouter.ai/docs/api_reference/limits.md",
        ),
        "nvidia": ProviderConfig(
            enabled=False,
            kind="openai",
            base_url="http://localhost:8000/v1",
            api_key_env="NVIDIA_API_KEY",
            models=[],
            free=True,
            source_url="https://docs.nvidia.com/nim/large-language-models/reference/api-reference.md",
        ),
        "huggingface": ProviderConfig(
            enabled=False,
            kind="openai",
            base_url="https://router.huggingface.co/v1",
            api_key_env="HF_TOKEN",
            models=[],
            source_url="https://huggingface.co/docs/inference-providers/guides/function-calling.md",
        ),
        "cerebras": ProviderConfig(
            enabled=False,
            kind="openai",
            base_url="https://api.cerebras.ai/v1",
            api_key_env="CEREBRAS_API_KEY",
            models=[],
            source_url="https://inference-docs.cerebras.ai/support/rate-limits",
        ),
    }
    return AppConfig(providers=providers, mode=ModeConfig(local_only=True))


def load_config(path: str | Path) -> AppConfig:
    config_path = Path(path)
    if not config_path.exists():
        cwd = Path.cwd()
        raise ConfigError(
            f"config file not found: {config_path} (resolved: {config_path.resolve()}; "
            f"working directory: {cwd}). Check the --config path, run from the repository "
            "root (the directory containing pyproject.toml, package.json, and src/), or omit "
            "--config to use built-in defaults (use --mock for an offline gateway)."
        )
    try:
        raw: Any = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        raise ConfigError(f"invalid YAML in {config_path}: {exc}") from exc
    if not isinstance(raw, dict):
        raise ConfigError(f"config root must be a mapping: {config_path}")
    try:
        return AppConfig.model_validate(raw)
    except Exception as exc:
        raise ConfigError(f"invalid config: {exc}") from exc


def merge_config(base: AppConfig, overrides: dict[str, Any]) -> AppConfig:
    data = base.model_dump()
    provider_defaults = default_config(mock=False).model_dump()["providers"]
    for key, value in overrides.items():
        if key == "providers" and isinstance(value, dict):
            for provider, settings in value.items():
                if provider not in data["providers"]:
                    template = provider_defaults.get(provider) or ProviderConfig().model_dump()
                    data["providers"][provider] = {**template, "enabled": False}
                data["providers"][provider].update(settings)
        else:
            data[key] = value
    return AppConfig.model_validate(data)
