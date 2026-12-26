from __future__ import annotations

import hashlib
import json
import sqlite3
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from ops.paths import resource_path
from ops.providers.base import ModelInfo
from ops.quota.limits import LimitRule


class DataHubStore:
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
        schema = resource_path("data_hub", "schema.sql")
        if schema.exists():
            sql = schema.read_text(encoding="utf-8")
            with self._connect() as connection:
                connection.executescript(sql)
                columns = {
                    str(row["name"])
                    for row in connection.execute("PRAGMA table_info(quota_limits)").fetchall()
                }
                for name, definition in {
                    "reset_rule": "TEXT",
                    "concurrency": "INTEGER",
                    "expires_at": "TEXT",
                }.items():
                    if name not in columns:
                        connection.execute(
                            f"ALTER TABLE quota_limits ADD COLUMN {name} {definition}"
                        )

    def upsert_source(
        self,
        source_id: str,
        *,
        source_type: str,
        title: str,
        url: str | None,
        fetched_at: str,
        verified_on: str | None,
        confidence: str,
        trust_level: str,
        license: str | None = None,
        notes: str | None = None,
    ) -> None:
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO sources (
                    source_id, source_type, title, url, license, fetched_at,
                    verified_on, confidence, trust_level, notes
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(source_id) DO UPDATE SET
                    source_type=excluded.source_type,
                    title=excluded.title,
                    url=excluded.url,
                    license=excluded.license,
                    fetched_at=excluded.fetched_at,
                    verified_on=excluded.verified_on,
                    confidence=excluded.confidence,
                    trust_level=excluded.trust_level,
                    notes=excluded.notes
                """,
                (
                    source_id,
                    source_type,
                    title,
                    url,
                    license,
                    fetched_at,
                    verified_on,
                    confidence,
                    trust_level,
                    notes,
                ),
            )

    def insert_snapshot(
        self,
        source_id: str,
        raw: bytes,
        *,
        parser: str,
        parser_version: str,
        captured_at: str,
        status: str = "ok",
    ) -> str:
        snapshot_id = f"snap-{uuid.uuid4().hex}"
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO snapshots (
                    snapshot_id, source_id, raw_hash, parser, parser_version,
                    captured_at, byte_count, status
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    snapshot_id,
                    source_id,
                    hashlib.sha256(raw).hexdigest(),
                    parser,
                    parser_version,
                    captured_at,
                    len(raw),
                    status,
                ),
            )
        return snapshot_id

    def latest_hash(self, source_id: str) -> str | None:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT raw_hash FROM snapshots WHERE source_id = ? "
                "ORDER BY captured_at DESC LIMIT 1",
                (source_id,),
            ).fetchone()
        return str(row["raw_hash"]) if row else None

    def insert_datum(
        self,
        snapshot_id: str,
        *,
        kind: str,
        subject: str,
        key: str,
        value: Any,
        unit: str | None = None,
        valid_from: str | None = None,
        observed_at: str | None = None,
        quality: float = 1.0,
        provenance: dict[str, Any] | None = None,
    ) -> str:
        datum_id = f"datum-{uuid.uuid4().hex}"
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO datums (
                    datum_id, snapshot_id, kind, subject, key, value, unit,
                    valid_from, valid_to, observed_at, quality, provenance
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, NULL, ?, ?, ?)
                """,
                (
                    datum_id,
                    snapshot_id,
                    kind,
                    subject,
                    key,
                    json.dumps(value, sort_keys=True, default=str),
                    unit,
                    valid_from,
                    observed_at,
                    max(0.0, min(1.0, quality)),
                    json.dumps(provenance or {}, sort_keys=True, default=str),
                ),
            )
        return datum_id

    def upsert_model(
        self,
        model: ModelInfo,
        *,
        source_url: str,
        verified_on: str,
        confidence: str,
    ) -> None:
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO model_catalog (
                    model_id, provider, display_name, context_window, tool_support,
                    input_price_usd, output_price_usd, free_tier, feedback_possible,
                    privacy_notes, source_url, verified_on, confidence
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(model_id) DO UPDATE SET
                    provider=excluded.provider,
                    display_name=excluded.display_name,
                    context_window=excluded.context_window,
                    tool_support=excluded.tool_support,
                    input_price_usd=excluded.input_price_usd,
                    output_price_usd=excluded.output_price_usd,
                    free_tier=excluded.free_tier,
                    feedback_possible=excluded.feedback_possible,
                    privacy_notes=excluded.privacy_notes,
                    source_url=excluded.source_url,
                    verified_on=excluded.verified_on,
                    confidence=excluded.confidence
                """,
                (
                    model.id,
                    model.provider,
                    model.id.split("/", 1)[-1],
                    model.context_window,
                    int(model.tools),
                    model.price_in,
                    model.price_out,
                    int(model.free),
                    int(model.feedback_possible),
                    None,
                    source_url,
                    verified_on,
                    confidence,
                ),
            )

    def upsert_limit(self, rule: LimitRule) -> None:
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO quota_limits (
                    limit_id, provider, model, rpm, rpd, tpm, tpd, window,
                    reset_rule, reset_timezone, concurrency, expires_at,
                    source_url, verified_on, confidence, notes
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(limit_id) DO UPDATE SET
                    rpm=excluded.rpm,
                    rpd=excluded.rpd,
                    tpm=excluded.tpm,
                    tpd=excluded.tpd,
                    window=excluded.window,
                    reset_rule=excluded.reset_rule,
                    reset_timezone=excluded.reset_timezone,
                    concurrency=excluded.concurrency,
                    expires_at=excluded.expires_at,
                    source_url=excluded.source_url,
                    verified_on=excluded.verified_on,
                    confidence=excluded.confidence,
                    notes=excluded.notes
                """,
                (
                    f"{rule.provider}|{rule.model}",
                    rule.provider,
                    rule.model,
                    rule.rpm,
                    rule.rpd,
                    rule.tpm,
                    rule.tpd,
                    rule.window,
                    rule.reset_rule,
                    rule.reset_timezone,
                    rule.concurrency,
                    rule.expires_at,
                    rule.source_url,
                    rule.verified_on,
                    rule.confidence,
                    rule.notes,
                ),
            )

    def upsert_benchmark(
        self,
        benchmark_id: str,
        *,
        name: str,
        task_type: str,
        model_id: str,
        score: float,
        source_url: str,
        verified_on: str,
        confidence: str,
    ) -> None:
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO benchmarks (
                    benchmark_id, name, task_type, model_id, score, cost_usd,
                    latency_ms, source_url, verified_on, confidence
                ) VALUES (?, ?, ?, ?, ?, NULL, NULL, ?, ?, ?)
                ON CONFLICT(benchmark_id) DO UPDATE SET
                    name=excluded.name,
                    task_type=excluded.task_type,
                    model_id=excluded.model_id,
                    score=excluded.score,
                    source_url=excluded.source_url,
                    verified_on=excluded.verified_on,
                    confidence=excluded.confidence
                """,
                (
                    benchmark_id,
                    name,
                    task_type,
                    model_id,
                    max(0.0, min(1.0, score)),
                    source_url,
                    verified_on,
                    confidence,
                ),
            )

    def start_run(self, run_id: str, collector: str, started_at: str) -> None:
        with self._connect() as connection:
            connection.execute(
                "INSERT OR REPLACE INTO ingestion_runs "
                "(run_id, started_at, collector, status, items_seen, items_written) "
                "VALUES (?, ?, ?, 'running', 0, 0)",
                (run_id, started_at, collector),
            )

    def finish_run(
        self,
        run_id: str,
        *,
        finished_at: str,
        status: str,
        items_seen: int,
        items_written: int,
        error: str | None = None,
    ) -> None:
        with self._connect() as connection:
            connection.execute(
                "UPDATE ingestion_runs SET finished_at=?, status=?, items_seen=?, "
                "items_written=?, error=? WHERE run_id=?",
                (
                    finished_at,
                    status,
                    max(0, items_seen),
                    max(0, items_written),
                    (error or "")[:300] or None,
                    run_id,
                ),
            )

    def datums_by_kind(self, kind: str) -> list[dict[str, Any]]:
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT datum_id, kind, subject, key, value, observed_at, quality, provenance "
                "FROM datums WHERE kind = ?",
                (kind,),
            ).fetchall()
        return [dict(row) for row in rows]

    def has_datum(self, kind: str, subject: str, key: str) -> bool:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT 1 FROM datums WHERE kind = ? AND subject = ? AND key = ? LIMIT 1",
                (kind, subject, key),
            ).fetchone()
        return row is not None

    def provenance(self, model: str) -> list[dict[str, Any]]:
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT kind, subject, key, value, unit, valid_from, observed_at, "
                "quality, provenance FROM datums WHERE subject = ? OR key LIKE ? "
                "ORDER BY kind, key LIMIT 200",
                (model, f"%{model}%"),
            ).fetchall()
        return [dict(row) for row in rows]

    def stale(self, thresholds: dict[str, int], *, today: str) -> list[dict[str, Any]]:
        result: list[dict[str, Any]] = []
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT kind, subject, key, observed_at, valid_from, provenance FROM datums"
            ).fetchall()
        for row in rows:
            observed = str(row["observed_at"] or row["valid_from"] or "")[:10]
            threshold = thresholds.get(str(row["kind"]), 30)
            if not observed:
                continue
            from datetime import date

            try:
                age = (date.fromisoformat(today) - date.fromisoformat(observed)).days
            except ValueError:
                continue
            if age > threshold:
                item = dict(row)
                item["age_days"] = age
                result.append(item)
        return result

    def list_sources(self, *, limit: int = 50, offset: int = 0) -> tuple[list[dict[str, Any]], int]:
        page_limit = max(1, min(200, int(limit)))
        page_offset = max(0, int(offset))
        with self._connect() as connection:
            total = int(connection.execute("SELECT COUNT(*) FROM sources").fetchone()[0])
            rows = connection.execute(
                "SELECT source_id, source_type, title, url, license, fetched_at, "
                "verified_on, confidence, trust_level, notes "
                "FROM sources ORDER BY source_id ASC LIMIT ? OFFSET ?",
                (page_limit, page_offset),
            ).fetchall()
        return [dict(row) for row in rows], total

    def list_runs(self, *, limit: int = 50, offset: int = 0) -> tuple[list[dict[str, Any]], int]:
        page_limit = max(1, min(200, int(limit)))
        page_offset = max(0, int(offset))
        with self._connect() as connection:
            total = int(connection.execute("SELECT COUNT(*) FROM ingestion_runs").fetchone()[0])
            rows = connection.execute(
                "SELECT run_id, started_at, finished_at, collector, status, "
                "items_seen, items_written, error "
                "FROM ingestion_runs ORDER BY started_at DESC, run_id DESC LIMIT ? OFFSET ?",
                (page_limit, page_offset),
            ).fetchall()
        return [dict(row) for row in rows], total
