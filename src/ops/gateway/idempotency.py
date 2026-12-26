from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any


class IdempotencyConflict(Exception):
    """Raised when an idempotency key is reused for a different request."""


class IdempotencyStore:
    """SQLite-backed replay cache for idempotent API mutations."""

    def __init__(self, path: str | Path) -> None:
        self.path = str(path)
        if self.path and not self.path.startswith(":"):
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        connection = sqlite3.connect(self.path, timeout=10.0)
        connection.row_factory = sqlite3.Row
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
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS api_idempotency (
                    scope TEXT NOT NULL,
                    idempotency_key TEXT NOT NULL,
                    request_hash TEXT NOT NULL,
                    status_code INTEGER NOT NULL,
                    response_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    PRIMARY KEY (scope, idempotency_key)
                )
                """
            )

    def lookup(
        self,
        scope: str,
        key: str,
        request_hash: str,
    ) -> tuple[int, dict[str, Any]] | None:
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT request_hash, status_code, response_json
                FROM api_idempotency
                WHERE scope = ? AND idempotency_key = ?
                """,
                (scope, key),
            ).fetchone()
        if row is None:
            return None
        if row["request_hash"] != request_hash:
            raise IdempotencyConflict("idempotency key was reused with a different request")
        try:
            body = json.loads(row["response_json"])
        except (TypeError, ValueError) as exc:
            raise IdempotencyConflict("stored idempotent response is unreadable") from exc
        if not isinstance(body, dict):
            raise IdempotencyConflict("stored idempotent response is unreadable")
        return int(row["status_code"]), body

    def save(
        self,
        scope: str,
        key: str,
        request_hash: str,
        status_code: int,
        body: dict[str, Any],
    ) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO api_idempotency
                    (scope, idempotency_key, request_hash, status_code, response_json, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT (scope, idempotency_key) DO UPDATE SET
                    request_hash = excluded.request_hash,
                    status_code = excluded.status_code,
                    response_json = excluded.response_json,
                    created_at = excluded.created_at
                """,
                (
                    scope,
                    key,
                    request_hash,
                    status_code,
                    json.dumps(body, sort_keys=True, separators=(",", ":")),
                    datetime.now(UTC).isoformat(),
                ),
            )
