from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any


class QuotaStore:
    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._init()

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        connection = sqlite3.connect(self.path, timeout=5.0)
        connection.row_factory = sqlite3.Row
        try:
            yield connection
            connection.commit()
        finally:
            connection.close()

    def _init(self) -> None:
        with self._connect() as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS quota_state (
                    scope_key TEXT PRIMARY KEY,
                    provider TEXT NOT NULL,
                    model TEXT NOT NULL,
                    minute_start REAL NOT NULL,
                    minute_requests INTEGER NOT NULL DEFAULT 0,
                    day_key TEXT NOT NULL,
                    daily_requests INTEGER NOT NULL DEFAULT 0,
                    request_tokens REAL NOT NULL DEFAULT 0,
                    token_tokens REAL NOT NULL DEFAULT 0,
                    last_refill REAL NOT NULL,
                    prompt_tokens INTEGER NOT NULL DEFAULT 0,
                    completion_tokens INTEGER NOT NULL DEFAULT 0,
                    blocked_until REAL NOT NULL DEFAULT 0,
                    expires_at REAL,
                    header_remaining_requests INTEGER,
                    header_reset_at REAL,
                    updated_at REAL NOT NULL
                )
                """
            )
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS quota_events (
                    event_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    provider TEXT NOT NULL,
                    model TEXT NOT NULL,
                    occurred_at REAL NOT NULL,
                    tokens INTEGER NOT NULL DEFAULT 0,
                    request_count INTEGER NOT NULL DEFAULT 0
                )
                """
            )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_quota_events_scope_time "
                "ON quota_events(provider, model, occurred_at)"
            )

    def load(self, scope_key: str) -> dict[str, Any] | None:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT * FROM quota_state WHERE scope_key = ?", (scope_key,)
            ).fetchone()
        return dict(row) if row else None

    def save(self, state: dict[str, Any]) -> None:
        columns = [
            "scope_key",
            "provider",
            "model",
            "minute_start",
            "minute_requests",
            "day_key",
            "daily_requests",
            "request_tokens",
            "token_tokens",
            "last_refill",
            "prompt_tokens",
            "completion_tokens",
            "blocked_until",
            "expires_at",
            "header_remaining_requests",
            "header_reset_at",
            "updated_at",
        ]
        values = [
            max(0, state.get(column, 0))
            if isinstance(state.get(column), (int, float))
            else state.get(column)
            for column in columns
        ]
        placeholders = ", ".join("?" for _ in columns)
        updates = ", ".join(f"{column}=excluded.{column}" for column in columns[1:])
        with self._connect() as connection:
            connection.execute(
                f"INSERT INTO quota_state ({', '.join(columns)}) VALUES ({placeholders}) "
                f"ON CONFLICT(scope_key) DO UPDATE SET {updates}",
                values,
            )

    def add_event(
        self,
        provider: str,
        model: str,
        *,
        occurred_at: float,
        tokens: int = 0,
        requests: int = 1,
    ) -> None:
        with self._connect() as connection:
            connection.execute(
                "INSERT INTO quota_events (provider, model, occurred_at, tokens, request_count) "
                "VALUES (?, ?, ?, ?, ?)",
                (provider, model, occurred_at, max(0, tokens), max(0, requests)),
            )

    def events_since(self, provider: str, model: str, since: float) -> list[dict[str, Any]]:
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT occurred_at, tokens, request_count FROM quota_events "
                "WHERE provider = ? AND model = ? AND occurred_at >= ?",
                (provider, model, since),
            ).fetchall()
        return [dict(row) for row in rows]
