from __future__ import annotations

import json
import sqlite3
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from ops.providers.base import ModelInfo


class CatalogStore:
    def __init__(self, path: str | Path = ".ops/ops.db") -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._init()

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        connection = sqlite3.connect(self.path)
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
                CREATE TABLE IF NOT EXISTS catalog_models (
                    model_id TEXT PRIMARY KEY,
                    provider TEXT NOT NULL,
                    display_name TEXT NOT NULL,
                    context_window INTEGER,
                    tools INTEGER NOT NULL,
                    is_free INTEGER NOT NULL,
                    feedback_possible INTEGER NOT NULL,
                    price_in REAL,
                    price_out REAL,
                    quality REAL NOT NULL,
                    latency_ms REAL NOT NULL,
                    fetched_at TEXT,
                    source_url TEXT,
                    raw TEXT NOT NULL
                )
                """
            )
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS model_preferences (
                    model_id TEXT PRIMARY KEY,
                    enabled INTEGER NOT NULL DEFAULT 1,
                    preferred INTEGER NOT NULL DEFAULT 0,
                    manual INTEGER NOT NULL DEFAULT 0,
                    updated_at TEXT NOT NULL
                )
                """
            )

    def upsert_many(self, models: list[ModelInfo]) -> int:
        with self._connect() as connection:
            for model in models:
                connection.execute(
                    """
                    INSERT INTO catalog_models (
                        model_id, provider, display_name, context_window, tools, is_free,
                        feedback_possible, price_in, price_out, quality, latency_ms,
                        fetched_at, source_url, raw
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(model_id) DO UPDATE SET
                        provider=excluded.provider,
                        display_name=excluded.display_name,
                        context_window=excluded.context_window,
                        tools=excluded.tools,
                        is_free=excluded.is_free,
                        feedback_possible=excluded.feedback_possible,
                        price_in=excluded.price_in,
                        price_out=excluded.price_out,
                        quality=excluded.quality,
                        latency_ms=excluded.latency_ms,
                        fetched_at=excluded.fetched_at,
                        source_url=excluded.source_url,
                        raw=excluded.raw
                    """,
                    (
                        model.id,
                        model.provider,
                        model.id.split("/", 1)[-1],
                        model.context_window,
                        int(model.tools),
                        int(model.free),
                        int(model.feedback_possible),
                        model.price_in,
                        model.price_out,
                        model.quality,
                        model.latency_ms,
                        model.fetched_at,
                        model.source_url,
                        json.dumps(model.raw, sort_keys=True),
                    ),
                )
        return len(models)

    def list_models(self, provider: str | None = None) -> list[ModelInfo]:
        with self._connect() as connection:
            if provider:
                rows = connection.execute(
                    "SELECT * FROM catalog_models WHERE provider = ? ORDER BY model_id",
                    (provider,),
                ).fetchall()
            else:
                rows = connection.execute(
                    "SELECT * FROM catalog_models ORDER BY model_id"
                ).fetchall()
        return [self._row_to_model(row) for row in rows]

    def get(self, model_id: str) -> ModelInfo | None:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT * FROM catalog_models WHERE model_id = ?",
                (model_id,),
            ).fetchone()
        return self._row_to_model(row) if row else None

    def preference(self, model_id: str) -> dict[str, Any] | None:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT enabled, preferred, manual, updated_at FROM model_preferences "
                "WHERE model_id = ?",
                (model_id,),
            ).fetchone()
        if row is None:
            return None
        return {
            "enabled": bool(row["enabled"]),
            "preferred": bool(row["preferred"]),
            "manual": bool(row["manual"]),
            "updated_at": row["updated_at"],
        }

    def set_preference(
        self,
        model_id: str,
        *,
        enabled: bool | None = None,
        preferred: bool | None = None,
        manual: bool | None = None,
    ) -> dict[str, Any]:
        with self._connect() as connection:
            existing = connection.execute(
                "SELECT enabled, preferred, manual FROM model_preferences WHERE model_id = ?",
                (model_id,),
            ).fetchone()
            new_enabled = (
                (existing["enabled"] if existing else 1) if enabled is None else int(enabled)
            )
            new_preferred = (
                (existing["preferred"] if existing else 0) if preferred is None else int(preferred)
            )
            new_manual = (existing["manual"] if existing else 0) if manual is None else int(manual)
            connection.execute(
                """
                INSERT INTO model_preferences (model_id, enabled, preferred, manual, updated_at)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(model_id) DO UPDATE SET
                    enabled=excluded.enabled,
                    preferred=excluded.preferred,
                    manual=excluded.manual,
                    updated_at=excluded.updated_at
                """,
                (
                    model_id,
                    new_enabled,
                    new_preferred,
                    new_manual,
                    time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                ),
            )
        return {
            "enabled": bool(new_enabled),
            "preferred": bool(new_preferred),
            "manual": bool(new_manual),
            "updated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        }

    def list_preferences(self) -> dict[str, dict[str, Any]]:
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT model_id, enabled, preferred, manual, updated_at FROM model_preferences"
            ).fetchall()
        return {
            str(row["model_id"]): {
                "enabled": bool(row["enabled"]),
                "preferred": bool(row["preferred"]),
                "manual": bool(row["manual"]),
                "updated_at": row["updated_at"],
            }
            for row in rows
        }

    def count(self) -> int:
        with self._connect() as connection:
            value = connection.execute("SELECT COUNT(*) FROM catalog_models").fetchone()[0]
        return int(value)

    def _row_to_model(self, row: sqlite3.Row) -> ModelInfo:
        return ModelInfo(
            id=str(row["model_id"]),
            provider=str(row["provider"]),
            context_window=row["context_window"],
            tools=bool(row["tools"]),
            free=bool(row["is_free"]),
            feedback_possible=bool(row["feedback_possible"]),
            price_in=row["price_in"],
            price_out=row["price_out"],
            quality=float(row["quality"]),
            latency_ms=float(row["latency_ms"]),
            fetched_at=row["fetched_at"],
            source_url=row["source_url"],
            raw=json.loads(str(row["raw"] or "{}")),
        )
