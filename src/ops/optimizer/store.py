"""SQLite persistence for optimizer evaluation runs and results."""

from __future__ import annotations

import builtins
import json
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

EVALUATION_STATUSES = {"pending", "running", "completed", "failed"}


def _now() -> str:
    return datetime.now(UTC).isoformat()


@dataclass(frozen=True)
class EvaluationRecord:
    eval_id: str
    task_type: str
    benchmark_version: str
    status: str
    live: bool
    models: tuple[dict[str, str], ...]
    summary: dict[str, Any] | None
    error: str | None
    created_at: str
    started_at: str | None
    completed_at: str | None
    updated_at: str
    result_count: int
    workspace_id: str | None = None
    user_id: str | None = None

    def as_dict(self) -> dict[str, Any]:
        return {
            "eval_id": self.eval_id,
            "task_type": self.task_type,
            "benchmark_version": self.benchmark_version,
            "status": self.status,
            "live": self.live,
            "models": [dict(item) for item in self.models],
            "summary": dict(self.summary) if self.summary is not None else None,
            "error": self.error,
            "created_at": self.created_at,
            "started_at": self.started_at,
            "completed_at": self.completed_at,
            "updated_at": self.updated_at,
            "result_count": self.result_count,
            "workspace_id": self.workspace_id,
            "user_id": self.user_id,
        }


class EvaluationStore:
    """Persisted evaluation history scoped by workspace."""

    def __init__(self, path: str | Path = ".ops/ops.db") -> None:
        self.path = str(path)
        if self.path and not self.path.startswith(":"):
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        connection = sqlite3.connect(self.path, timeout=10.0)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        try:
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS optimizer_evaluations (
                    eval_id TEXT PRIMARY KEY,
                    workspace_id TEXT,
                    user_id TEXT,
                    task_type TEXT NOT NULL,
                    benchmark_version TEXT NOT NULL,
                    status TEXT NOT NULL,
                    live INTEGER NOT NULL DEFAULT 0,
                    models_json TEXT NOT NULL DEFAULT '[]',
                    summary_json TEXT,
                    error TEXT,
                    created_at TEXT NOT NULL,
                    started_at TEXT,
                    completed_at TEXT,
                    updated_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS ix_optimizer_evaluations_workspace
                    ON optimizer_evaluations (workspace_id, created_at DESC);
                CREATE INDEX IF NOT EXISTS ix_optimizer_evaluations_status
                    ON optimizer_evaluations (status);
                CREATE TABLE IF NOT EXISTS optimizer_evaluation_results (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    eval_id TEXT NOT NULL
                        REFERENCES optimizer_evaluations(eval_id) ON DELETE CASCADE,
                    task_id TEXT NOT NULL,
                    model_id TEXT NOT NULL,
                    provider TEXT NOT NULL,
                    success INTEGER NOT NULL,
                    correctness_score REAL NOT NULL,
                    tool_success INTEGER NOT NULL,
                    latency_ms REAL NOT NULL,
                    cost_usd REAL,
                    error_message TEXT,
                    output_hash TEXT,
                    created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS ix_optimizer_evaluation_results_eval
                    ON optimizer_evaluation_results (eval_id, id);
                """
            )

    def _row(self, row: sqlite3.Row) -> EvaluationRecord:
        try:
            models = json.loads(str(row["models_json"] or "[]"))
            if not isinstance(models, list):
                models = []
        except (TypeError, ValueError):
            models = []
        summary: dict[str, Any] | None = None
        raw_summary = row["summary_json"]
        if raw_summary:
            try:
                parsed = json.loads(str(raw_summary))
                if isinstance(parsed, dict):
                    summary = parsed
            except (TypeError, ValueError):
                summary = None
        return EvaluationRecord(
            eval_id=str(row["eval_id"]),
            task_type=str(row["task_type"]),
            benchmark_version=str(row["benchmark_version"]),
            status=str(row["status"]),
            live=bool(row["live"]),
            models=tuple(
                {
                    "model_id": str(item.get("model_id", "")),
                    "provider": str(item.get("provider", "")),
                }
                for item in models
                if isinstance(item, dict)
            ),
            summary=summary,
            error=str(row["error"]) if row["error"] is not None else None,
            created_at=str(row["created_at"]),
            started_at=str(row["started_at"]) if row["started_at"] is not None else None,
            completed_at=str(row["completed_at"]) if row["completed_at"] is not None else None,
            updated_at=str(row["updated_at"]),
            result_count=int(row["result_count"] or 0),
            workspace_id=str(row["workspace_id"]) if row["workspace_id"] is not None else None,
            user_id=str(row["user_id"]) if row["user_id"] is not None else None,
        )

    def _select(self, where: str, params: list[Any], suffix: str = "") -> list[sqlite3.Row]:
        query = (
            "SELECT e.*, (SELECT COUNT(*) FROM optimizer_evaluation_results r "
            "WHERE r.eval_id = e.eval_id) AS result_count "
            f"FROM optimizer_evaluations e {where} {suffix}"
        )
        with self._connect() as conn:
            return conn.execute(query, params).fetchall()

    def create(
        self,
        *,
        eval_id: str,
        task_type: str,
        benchmark_version: str,
        models: list[dict[str, str]],
        live: bool = False,
        workspace_id: str | None = None,
        user_id: str | None = None,
        status: str = "running",
    ) -> EvaluationRecord:
        if status not in EVALUATION_STATUSES:
            raise ValueError(f"unknown evaluation status: {status}")
        now = _now()
        started_at = now if status in {"running", "completed"} else None
        completed_at = now if status in {"completed", "failed"} else None
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO optimizer_evaluations (
                    eval_id, workspace_id, user_id, task_type, benchmark_version,
                    status, live, models_json, summary_json, error,
                    created_at, started_at, completed_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, NULL, NULL, ?, ?, ?, ?)
                """,
                (
                    eval_id,
                    workspace_id,
                    user_id,
                    task_type,
                    benchmark_version,
                    status,
                    int(live),
                    json.dumps(models, sort_keys=True, separators=(",", ":")),
                    now,
                    started_at,
                    completed_at,
                    now,
                ),
            )
        record = self.get(eval_id, workspace_id=workspace_id)
        if record is None:
            record = self.get(eval_id)
        if record is None:
            raise RuntimeError("evaluation record was not persisted")
        return record

    def complete(
        self,
        eval_id: str,
        *,
        summary: dict[str, Any],
        results: list[dict[str, Any]],
    ) -> EvaluationRecord | None:
        now = _now()
        with self._connect() as conn:
            exists = conn.execute(
                "SELECT 1 FROM optimizer_evaluations WHERE eval_id = ?",
                (eval_id,),
            ).fetchone()
            if exists is None:
                return None
            conn.execute(
                "DELETE FROM optimizer_evaluation_results WHERE eval_id = ?",
                (eval_id,),
            )
            for result in results:
                conn.execute(
                    """
                    INSERT INTO optimizer_evaluation_results (
                        eval_id, task_id, model_id, provider, success,
                        correctness_score, tool_success, latency_ms, cost_usd,
                        error_message, output_hash, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        eval_id,
                        str(result.get("task_id", "")),
                        str(result.get("model_id", "")),
                        str(result.get("provider", "")),
                        int(bool(result.get("success", False))),
                        float(result.get("correctness_score", 0.0)),
                        int(bool(result.get("tool_success", False))),
                        float(result.get("latency_ms", 0.0)),
                        result.get("cost_usd"),
                        result.get("error_message"),
                        result.get("output_hash"),
                        now,
                    ),
                )
            conn.execute(
                """
                UPDATE optimizer_evaluations
                SET status = 'completed', summary_json = ?, error = NULL,
                    completed_at = ?, updated_at = ?
                WHERE eval_id = ?
                """,
                (
                    json.dumps(summary, sort_keys=True, separators=(",", ":")),
                    now,
                    now,
                    eval_id,
                ),
            )
        return self.get(eval_id)

    def fail(self, eval_id: str, error: str) -> EvaluationRecord | None:
        now = _now()
        message = error.replace("\r", " ").replace("\n", " ")[:500]
        with self._connect() as conn:
            cursor = conn.execute(
                """
                UPDATE optimizer_evaluations
                SET status = 'failed', error = ?, completed_at = ?, updated_at = ?
                WHERE eval_id = ?
                """,
                (message, now, now, eval_id),
            )
            if cursor.rowcount == 0:
                return None
        return self.get(eval_id)

    def get(self, eval_id: str, *, workspace_id: str | None = None) -> EvaluationRecord | None:
        where = "WHERE e.eval_id = ?"
        params: list[Any] = [eval_id]
        if workspace_id is not None:
            where += " AND e.workspace_id = ?"
            params.append(workspace_id)
        rows = self._select(where, params, "LIMIT 1")
        return self._row(rows[0]) if rows else None

    def list(
        self,
        *,
        workspace_id: str | None = None,
        status: str | None = None,
        task_type: str | None = None,
        limit: int = 20,
        offset: int = 0,
    ) -> tuple[list[EvaluationRecord], int]:
        clauses: list[str] = []
        params: list[Any] = []
        if workspace_id is not None:
            clauses.append("e.workspace_id = ?")
            params.append(workspace_id)
        if status is not None:
            clauses.append("e.status = ?")
            params.append(status)
        if task_type is not None:
            clauses.append("e.task_type = ?")
            params.append(task_type)
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        with self._connect() as conn:
            total_row = conn.execute(
                f"SELECT COUNT(*) AS total FROM optimizer_evaluations e {where}",
                params,
            ).fetchone()
            rows = conn.execute(
                "SELECT e.*, (SELECT COUNT(*) FROM optimizer_evaluation_results r "
                "WHERE r.eval_id = e.eval_id) AS result_count "
                f"FROM optimizer_evaluations e {where} "
                "ORDER BY e.created_at DESC, e.eval_id DESC LIMIT ? OFFSET ?",
                [*params, limit, offset],
            ).fetchall()
        total = int(total_row["total"]) if total_row else 0
        return [self._row(row) for row in rows], total

    def model_outcomes(self, *, workspace_id: str | None = None) -> builtins.list[dict[str, Any]]:
        """Aggregate completed evaluation results per model for reliability scoring."""
        clauses = ["e.status = 'completed'"]
        params: list[Any] = []
        if workspace_id is not None:
            clauses.append("e.workspace_id = ?")
            params.append(workspace_id)
        where = " AND ".join(clauses)
        with self._connect() as conn:
            rows = conn.execute(
                f"""
                SELECT
                    r.model_id AS model_id,
                    r.provider AS provider,
                    COUNT(*) AS attempts,
                    SUM(r.success) AS successes,
                    AVG(r.correctness_score) AS avg_correctness,
                    AVG(r.tool_success) AS avg_tool_success,
                    AVG(r.latency_ms) AS avg_latency_ms
                FROM optimizer_evaluation_results r
                JOIN optimizer_evaluations e ON e.eval_id = r.eval_id
                WHERE {where}
                GROUP BY r.model_id, r.provider
                ORDER BY r.model_id, r.provider
                """,
                params,
            ).fetchall()
        return [
            {
                "model_id": str(row["model_id"]),
                "provider": str(row["provider"]),
                "attempts": int(row["attempts"] or 0),
                "successes": int(row["successes"] or 0),
                "avg_correctness": float(row["avg_correctness"] or 0.0),
                "avg_tool_success": float(row["avg_tool_success"] or 0.0),
                "avg_latency_ms": float(row["avg_latency_ms"] or 0.0),
            }
            for row in rows
        ]

    def results(
        self,
        eval_id: str,
        *,
        workspace_id: str | None = None,
        limit: int = 100,
        offset: int = 0,
    ) -> tuple[builtins.list[dict[str, Any]], int] | None:
        record = self.get(eval_id, workspace_id=workspace_id)
        if record is None:
            return None
        with self._connect() as conn:
            total_row = conn.execute(
                "SELECT COUNT(*) AS total FROM optimizer_evaluation_results WHERE eval_id = ?",
                (eval_id,),
            ).fetchone()
            rows = conn.execute(
                "SELECT * FROM optimizer_evaluation_results WHERE eval_id = ? "
                "ORDER BY id ASC LIMIT ? OFFSET ?",
                (eval_id, limit, offset),
            ).fetchall()
        total = int(total_row["total"]) if total_row else 0
        items = [
            {
                "task_id": str(row["task_id"]),
                "model_id": str(row["model_id"]),
                "provider": str(row["provider"]),
                "success": bool(row["success"]),
                "correctness_score": float(row["correctness_score"]),
                "tool_success": bool(row["tool_success"]),
                "latency_ms": float(row["latency_ms"]),
                "cost_usd": float(row["cost_usd"]) if row["cost_usd"] is not None else None,
                "error_message": str(row["error_message"])
                if row["error_message"] is not None
                else None,
                "output_hash": str(row["output_hash"]) if row["output_hash"] is not None else None,
            }
            for row in rows
        ]
        return items, total
