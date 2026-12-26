from __future__ import annotations

import sqlite3
from contextlib import closing
from pathlib import Path

from alembic import command
from alembic.config import Config

from ops.optimizer.store import EvaluationStore
from ops.paths import resource_path

REVISION = "0003_optimizer_evaluations"
PREVIOUS = "0002_p06_ownership_and_entities"
EVALUATION_TABLES = {"optimizer_evaluations", "optimizer_evaluation_results"}
EVALUATION_COLUMNS = {
    "eval_id",
    "workspace_id",
    "user_id",
    "task_type",
    "benchmark_version",
    "status",
    "live",
    "models_json",
    "summary_json",
    "error",
    "created_at",
    "started_at",
    "completed_at",
    "updated_at",
}
RESULT_COLUMNS = {
    "id",
    "eval_id",
    "task_id",
    "model_id",
    "provider",
    "success",
    "correctness_score",
    "tool_success",
    "latency_ms",
    "cost_usd",
    "error_message",
    "output_hash",
    "created_at",
}
EVALUATION_INDEXES = {
    "ix_optimizer_evaluations_workspace",
    "ix_optimizer_evaluations_status",
    "ix_optimizer_evaluation_results_eval",
}


def _alembic_config(database: Path) -> Config:
    config = Config(str(resource_path("alembic.ini")))
    config.set_main_option("script_location", str(resource_path("migrations")))
    config.attributes["ops_database_url"] = f"sqlite:///{database}"
    return config


def _tables(connection: sqlite3.Connection) -> set[str]:
    return {
        str(row[0])
        for row in connection.execute("SELECT name FROM sqlite_master WHERE type = 'table'")
    }


def _columns(connection: sqlite3.Connection, table: str) -> set[str]:
    return {str(row[1]) for row in connection.execute(f"PRAGMA table_info({table})")}


def _indexes(connection: sqlite3.Connection, table: str) -> set[str]:
    return {
        str(row[1])
        for row in connection.execute(f"PRAGMA index_list({table})")
        if not str(row[1]).startswith("sqlite_autoindex_")
    }


def _revision(connection: sqlite3.Connection) -> str:
    row = connection.execute("SELECT version_num FROM alembic_version").fetchone()
    assert row is not None
    return str(row[0])


def _record(store: EvaluationStore, eval_id: str) -> None:
    store.create(
        eval_id=eval_id,
        task_type="debugging",
        benchmark_version="benchmarks-v1",
        models=[{"model_id": "mock/strong", "provider": "mock"}],
        workspace_id="ws_a",
        user_id="user_a",
    )
    store.complete(
        eval_id,
        summary={"total_cases": 1},
        results=[
            {
                "task_id": "debug_failing_test",
                "model_id": "mock/strong",
                "provider": "mock",
                "success": True,
                "correctness_score": 1.0,
                "tool_success": True,
                "latency_ms": 12.0,
                "cost_usd": None,
                "error_message": None,
                "output_hash": "digest",
            }
        ],
    )


def test_evaluation_migration_creates_schema_on_fresh_database(tmp_path: Path) -> None:
    database = tmp_path / "ops.db"
    config = _alembic_config(database)
    command.upgrade(config, "head")

    with closing(sqlite3.connect(database)) as connection, connection:
        assert _revision(connection) == REVISION
        assert EVALUATION_TABLES <= _tables(connection)
        assert EVALUATION_COLUMNS <= _columns(connection, "optimizer_evaluations")
        assert RESULT_COLUMNS <= _columns(connection, "optimizer_evaluation_results")
        assert EVALUATION_INDEXES <= (
            _indexes(connection, "optimizer_evaluations")
            | _indexes(connection, "optimizer_evaluation_results")
        )
        foreign_keys = connection.execute(
            "PRAGMA foreign_key_list(optimizer_evaluation_results)"
        ).fetchall()
        assert any(
            row[2] == "optimizer_evaluations" and row[3] == "eval_id" and row[6] == "CASCADE"
            for row in foreign_keys
        )

    store = EvaluationStore(database)
    _record(store, "eval_fresh")
    command.upgrade(config, "head")
    assert store.get("eval_fresh") is not None

    command.downgrade(config, PREVIOUS)
    with closing(sqlite3.connect(database)) as connection, connection:
        assert _revision(connection) == PREVIOUS
        assert EVALUATION_TABLES <= _tables(connection)
        assert connection.execute(
            "SELECT COUNT(*) FROM optimizer_evaluations WHERE eval_id = 'eval_fresh'"
        ).fetchone() == (1,)
    assert store.results("eval_fresh") is not None

    command.upgrade(config, "head")
    record = store.get("eval_fresh")
    assert record is not None
    assert record.result_count == 1


def test_evaluation_migration_preserves_existing_store_records(tmp_path: Path) -> None:
    database = tmp_path / "ops.db"
    config = _alembic_config(database)
    command.upgrade(config, PREVIOUS)

    store = EvaluationStore(database)
    _record(store, "eval_existing")
    with closing(sqlite3.connect(database)) as connection, connection:
        assert _revision(connection) == PREVIOUS
        connection.execute("DROP INDEX ix_optimizer_evaluations_workspace")

    command.upgrade(config, "head")
    with closing(sqlite3.connect(database)) as connection, connection:
        assert _revision(connection) == REVISION
        assert _indexes(connection, "optimizer_evaluations") == {
            "ix_optimizer_evaluations_workspace",
            "ix_optimizer_evaluations_status",
        }
        assert _indexes(connection, "optimizer_evaluation_results") == {
            "ix_optimizer_evaluation_results_eval",
        }
        assert connection.execute(
            "SELECT COUNT(*) FROM optimizer_evaluations WHERE eval_id = 'eval_existing'"
        ).fetchone() == (1,)
        assert connection.execute(
            "SELECT COUNT(*) FROM optimizer_evaluation_results WHERE eval_id = 'eval_existing'"
        ).fetchone() == (1,)

    command.upgrade(config, "head")
    reloaded = EvaluationStore(database)
    record = reloaded.get("eval_existing", workspace_id="ws_a")
    assert record is not None
    assert record.status == "completed"
    assert record.result_count == 1
    assert reloaded.get("eval_existing", workspace_id="ws_b") is None
    page = reloaded.results("eval_existing", workspace_id="ws_a")
    assert page is not None
    results, total = page
    assert total == 1
    assert results[0]["task_id"] == "debug_failing_test"


def test_evaluation_migration_completes_partial_runtime_schema(tmp_path: Path) -> None:
    database = tmp_path / "ops.db"
    store = EvaluationStore(database)
    store.create(
        eval_id="eval_partial",
        task_type="code_review",
        benchmark_version="benchmarks-v1",
        models=[{"model_id": "mock/mid", "provider": "mock"}],
        workspace_id="ws_a",
        status="pending",
    )
    with closing(sqlite3.connect(database)) as connection, connection:
        connection.execute("DROP TABLE optimizer_evaluation_results")
        assert EVALUATION_TABLES & _tables(connection) == {"optimizer_evaluations"}

    config = _alembic_config(database)
    command.upgrade(config, "head")
    with closing(sqlite3.connect(database)) as connection, connection:
        assert _revision(connection) == REVISION
        assert EVALUATION_TABLES <= _tables(connection)
        assert "optimizer_evaluation_results" in _tables(connection)
        assert connection.execute(
            "SELECT COUNT(*) FROM optimizer_evaluations WHERE eval_id = 'eval_partial'"
        ).fetchone() == (1,)
        assert _indexes(connection, "optimizer_evaluation_results") >= {
            "ix_optimizer_evaluation_results_eval",
        }

    reloaded = EvaluationStore(database)
    record = reloaded.get("eval_partial")
    assert record is not None
    assert record.status == "pending"
    assert record.result_count == 0
