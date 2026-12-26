from __future__ import annotations

from pathlib import Path

import pytest
import pytest_asyncio
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from ops.config import AppConfig, ProviderConfig, default_config
from ops.gateway.app import create_app
from ops.gateway.state import GatewayState


@pytest.fixture
def config(tmp_path: Path) -> AppConfig:
    result = default_config(mock=True)
    result.storage.sqlite = str(tmp_path / "ops.db")
    result.storage.secret_store = str(tmp_path / "secrets")
    result.storage.metadata_file = str(tmp_path / "secrets" / "index")
    result.storage.data_hub = str(tmp_path / "data_hub.db")
    result.storage.priors = str(tmp_path / "priors.yaml")
    result.storage.explain_log = str(tmp_path / "explain.jsonl")
    result.storage.router_lab = str(tmp_path / "router_lab.jsonl")
    result.storage.bandit_stats = str(tmp_path / "bandit_stats.json")
    result.storage.success_model = str(tmp_path / "success_model.json")
    result.storage.verification_log = str(tmp_path / "verification.jsonl")
    result.storage.eval_reports = str(tmp_path / "eval")
    result.storage.collector_log = str(tmp_path / "collector.jsonl")
    result.storage.variables = str(tmp_path / "variables.yaml")
    result.storage.uploads = str(tmp_path / "uploads")
    result.storage.index = str(tmp_path / "index.sqlite")
    result.storage.checkpoints = str(tmp_path / "checkpoints")
    result.storage.memory = str(tmp_path / "memory")
    result.storage.research_cache = str(tmp_path / "research_cache.json")
    result.storage.gate = str(tmp_path / "gate.json")
    result.storage.forecast_history = str(tmp_path / "forecast_history.jsonl")
    result.storage.reports = str(tmp_path / "reports")
    result.storage.auth = str(tmp_path / "auth.db")
    result.storage.update_cache = str(tmp_path / "update.json")
    result.service.pid_file = str(tmp_path / "ops.pid")
    result.service.log_file = str(tmp_path / "logs" / "gateway.log")
    result.auth.pbkdf2_iterations = 1000
    result.server.allowed_hosts = ["test"]
    result.collector.config_file = str(tmp_path / "hub_schedule.json")
    result.quota.limits_file = str(tmp_path / "limits.yaml")
    result.tasks.workspace_root = str(tmp_path)
    return result


@pytest.fixture
def state(config: AppConfig) -> GatewayState:
    runtime = GatewayState(config)
    try:
        yield runtime
    finally:
        runtime.close()


@pytest.fixture
def dual_mock_state(config: AppConfig) -> GatewayState:
    config.providers["mock2"] = ProviderConfig(
        enabled=True,
        kind="mock",
        free=True,
        quality=0.7,
        latency_ms=0.0,
    )
    runtime = GatewayState(config)
    try:
        yield runtime
    finally:
        runtime.close()


@pytest.fixture
def app(state: GatewayState) -> FastAPI:
    return create_app(state)


@pytest_asyncio.fixture
async def client(app: FastAPI) -> AsyncClient:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as async_client:
        yield async_client
