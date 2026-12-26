from __future__ import annotations

import sqlite3
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from ops.agents.approvals import ApprovalStore
from ops.agents.workspace_history import WorkspaceHistoryStore
from ops.catalog.store import CatalogStore
from ops.config import AppConfig
from ops.gateway.state import GatewayState
from ops.handoff.checkpoint import CheckpointStore
from ops.hub.store import DataHubStore
from ops.quota.store import QuotaStore
from ops.workflows.store import WorkflowStore


def _assert_closed(connection: sqlite3.Connection) -> None:
    with pytest.raises(sqlite3.ProgrammingError):
        connection.execute("SELECT 1")


@pytest.mark.parametrize(
    "factory",
    [
        lambda tmp: CatalogStore(tmp / "catalog.db"),
        lambda tmp: DataHubStore(tmp / "hub.db"),
        lambda tmp: QuotaStore(tmp / "quota.db"),
        lambda tmp: CheckpointStore(tmp / "checkpoints.db", tmp / "checkpoints"),
        lambda tmp: ApprovalStore(tmp / "approvals.db"),
        lambda tmp: WorkspaceHistoryStore(tmp / "history.db"),
    ],
)
def test_transient_store_connections_close_after_context(
    tmp_path: Path,
    factory: Callable[[Path], Any],
) -> None:
    store = factory(tmp_path)
    with store._connect() as connection:
        assert connection.execute("SELECT 1").fetchone()[0] == 1
    _assert_closed(connection)


def test_workflow_store_close_releases_connection(tmp_path: Path) -> None:
    store = WorkflowStore(tmp_path / "workflows.db")
    connection = store.connection
    store.close()
    _assert_closed(connection)


def test_gateway_state_close_releases_persistent_connections(
    config: AppConfig,
) -> None:
    state = GatewayState(config)
    connections = [
        state.tasks.connection,
        state.project_memory.connection,
        state.index.connection,
        state.workflows.connection,
    ]
    state.close()
    for connection in connections:
        _assert_closed(connection)
