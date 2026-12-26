"""Local SQLite FTS5 index with deterministic optional embeddings."""

from __future__ import annotations

import fnmatch
import hashlib
import os
import re
import sqlite3
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ops.config import IndexConfig
from ops.index.embed import EMBEDDING_MODEL, cosine, hash_embedding, pack_vector, unpack_vector
from ops.index.symbols import extract_symbols
from ops.uploads.text import extract_chunks

TOKEN_RE = re.compile(r"[A-Za-z0-9_]+")
BINARY_EXTENSIONS = {
    ".png",
    ".jpg",
    ".jpeg",
    ".gif",
    ".pdf",
    ".docx",
    ".zip",
    ".tar",
    ".gz",
    ".tgz",
    ".enc",
}


@dataclass
class IndexReport:
    files_indexed: int = 0
    files_skipped: int = 0
    chunks_indexed: int = 0
    skipped: list[tuple[str, str]] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return {
            "files_indexed": self.files_indexed,
            "files_skipped": self.files_skipped,
            "chunks_indexed": self.chunks_indexed,
            "skipped": [{"name": name, "reason": reason} for name, reason in self.skipped],
        }


@dataclass(frozen=True)
class SearchResult:
    chunk_id: int
    path: str
    title: str
    text: str
    symbol_path: str
    source: str
    status: str
    start_line: int
    end_line: int
    score: float

    def as_dict(self) -> dict[str, Any]:
        return {
            "chunk_id": self.chunk_id,
            "path": self.path,
            "title": self.title,
            "text": self.text,
            "symbol_path": self.symbol_path,
            "source": self.source,
            "status": self.status,
            "start_line": self.start_line,
            "end_line": self.end_line,
            "score": self.score,
        }


def count_tokens(text: str) -> int:
    return max(1, len(text) // 4)


def index_scope(workspace_id: str | None, project_root: str | Path | None = None) -> str:
    if not workspace_id or not project_root:
        return ""
    return f"{workspace_id}::{Path(project_root).resolve()}"


def _ignored_by_rules(rules: Any, relative: str) -> bool:
    parts = relative.split("/")
    for index in range(1, len(parts)):
        if rules.matches("/".join(parts[:index]), is_dir=True):
            return True
    return bool(rules.matches(relative))


def discover_index_paths(
    root: str | Path, exclude_globs: Sequence[str] | None = None
) -> list[Path]:
    from ops.agents.workspace import Workspace, WorkspaceError

    project_root = Path(root).resolve()
    try:
        workspace = Workspace(project_root)
    except WorkspaceError:
        return []
    patterns = list(exclude_globs or ())
    paths: list[Path] = []
    for current, dirnames, filenames in os.walk(project_root):
        current_path = Path(current)
        kept_dirs: list[str] = []
        for name in sorted(dirnames):
            child = current_path / name
            relative = child.relative_to(project_root).as_posix()
            if (
                name in workspace.skips
                or name.startswith(".")
                or child.is_symlink()
                or workspace.is_ignored(relative, is_dir=True)
                or _is_excluded(child, project_root, patterns)
            ):
                continue
            kept_dirs.append(name)
        dirnames[:] = kept_dirs
        for name in sorted(filenames):
            child = current_path / name
            if name.startswith(".") or child.is_symlink():
                continue
            relative = child.relative_to(project_root).as_posix()
            if (
                workspace.is_ignored(relative)
                or workspace.is_secret_path(relative)
                or _is_excluded(child, project_root, patterns)
            ):
                continue
            paths.append(child)
    return paths


def _fts_query(query: str) -> str:
    tokens = TOKEN_RE.findall(query)
    if not tokens:
        return '""'
    return " OR ".join('"' + token.replace('"', '""') + '"' for token in tokens)


def _is_excluded(path: Path, root: Path, patterns: Sequence[str]) -> bool:
    relative = path.resolve().relative_to(root).as_posix()
    return any(
        fnmatch.fnmatch(relative, pattern) or fnmatch.fnmatch(path.name, pattern)
        for pattern in patterns
    )


class IndexStore:
    def __init__(self, path: str | Path, config: IndexConfig) -> None:
        self.path = Path(path)
        self.config = config
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.connection = sqlite3.connect(self.path, timeout=5.0)
        self.connection.row_factory = sqlite3.Row
        self.fts_available = self._init()

    def _init(self) -> bool:
        self.connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS files (
                file_id INTEGER PRIMARY KEY,
                scope TEXT NOT NULL DEFAULT '',
                rel_path TEXT NOT NULL,
                abs_path TEXT NOT NULL,
                content_hash TEXT NOT NULL,
                mtime_ns INTEGER NOT NULL,
                size_bytes INTEGER NOT NULL,
                parse_status TEXT NOT NULL,
                UNIQUE(scope, rel_path)
            );
            CREATE TABLE IF NOT EXISTS chunks (
                chunk_id INTEGER PRIMARY KEY,
                file_id INTEGER NOT NULL REFERENCES files(file_id) ON DELETE CASCADE,
                scope TEXT NOT NULL DEFAULT '',
                rel_path TEXT NOT NULL,
                language TEXT NOT NULL,
                symbol_path TEXT NOT NULL,
                title TEXT NOT NULL,
                body TEXT NOT NULL,
                doc TEXT NOT NULL,
                start_line INTEGER NOT NULL,
                end_line INTEGER NOT NULL,
                token_count INTEGER NOT NULL,
                content_hash TEXT NOT NULL,
                source TEXT NOT NULL,
                status TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS embeddings (
                chunk_id INTEGER PRIMARY KEY REFERENCES chunks(chunk_id) ON DELETE CASCADE,
                model TEXT NOT NULL,
                vector BLOB NOT NULL
            );
            """
        )
        self._migrate_scope()
        self.connection.executescript(
            """
            CREATE INDEX IF NOT EXISTS files_scope_rel_idx ON files(scope, rel_path);
            CREATE INDEX IF NOT EXISTS chunks_file_id_idx ON chunks(file_id);
            CREATE INDEX IF NOT EXISTS chunks_scope_idx ON chunks(scope);
            CREATE INDEX IF NOT EXISTS chunks_symbol_path_idx ON chunks(symbol_path);
            CREATE INDEX IF NOT EXISTS chunks_content_hash_idx ON chunks(content_hash);
            """
        )
        try:
            self.connection.executescript(
                """
                CREATE VIRTUAL TABLE IF NOT EXISTS chunks_fts USING fts5(
                    title,
                    symbol_path,
                    body,
                    doc,
                    rel_path,
                    tokenize = "unicode61 remove_diacritics 0 tokenchars '_'",
                    prefix = '2 3 4',
                    content = 'chunks',
                    content_rowid = 'chunk_id',
                    columnsize = 1,
                    detail = full
                );
                CREATE TRIGGER IF NOT EXISTS chunks_ai AFTER INSERT ON chunks BEGIN
                    INSERT INTO chunks_fts(rowid, title, symbol_path, body, doc, rel_path)
                    VALUES (
                        new.chunk_id, new.title, new.symbol_path,
                        new.body, new.doc, new.rel_path
                    );
                END;
                CREATE TRIGGER IF NOT EXISTS chunks_ad AFTER DELETE ON chunks BEGIN
                    INSERT INTO chunks_fts(
                        chunks_fts, rowid, title, symbol_path, body, doc, rel_path
                    )
                    VALUES (
                        'delete', old.chunk_id, old.title, old.symbol_path,
                        old.body, old.doc, old.rel_path
                    );
                END;
                CREATE TRIGGER IF NOT EXISTS chunks_au AFTER UPDATE ON chunks BEGIN
                    INSERT INTO chunks_fts(
                        chunks_fts, rowid, title, symbol_path, body, doc, rel_path
                    )
                    VALUES (
                        'delete', old.chunk_id, old.title, old.symbol_path,
                        old.body, old.doc, old.rel_path
                    );
                    INSERT INTO chunks_fts(rowid, title, symbol_path, body, doc, rel_path)
                    VALUES (
                        new.chunk_id, new.title, new.symbol_path,
                        new.body, new.doc, new.rel_path
                    );
                END;
                """
            )
            available = True
        except sqlite3.OperationalError:
            available = False
        self.connection.commit()
        return available

    def _migrate_scope(self) -> None:
        file_columns = {str(row[1]) for row in self.connection.execute("PRAGMA table_info(files)")}
        if "scope" not in file_columns:
            self.connection.executescript(
                """
                CREATE TABLE files_scoped (
                    file_id INTEGER PRIMARY KEY,
                    scope TEXT NOT NULL DEFAULT '',
                    rel_path TEXT NOT NULL,
                    abs_path TEXT NOT NULL,
                    content_hash TEXT NOT NULL,
                    mtime_ns INTEGER NOT NULL,
                    size_bytes INTEGER NOT NULL,
                    parse_status TEXT NOT NULL,
                    UNIQUE(scope, rel_path)
                );
                INSERT INTO files_scoped(
                    file_id, scope, rel_path, abs_path, content_hash,
                    mtime_ns, size_bytes, parse_status
                )
                SELECT file_id, '', rel_path, abs_path, content_hash,
                    mtime_ns, size_bytes, parse_status
                FROM files;
                DROP TABLE files;
                ALTER TABLE files_scoped RENAME TO files;
                """
            )
        chunk_columns = {
            str(row[1]) for row in self.connection.execute("PRAGMA table_info(chunks)")
        }
        if "scope" not in chunk_columns:
            self.connection.execute("ALTER TABLE chunks ADD COLUMN scope TEXT NOT NULL DEFAULT ''")

    def _file_hash(self, path: Path) -> str:
        return hashlib.sha256(path.read_bytes()).hexdigest()

    def _delete_file(self, file_id: int) -> None:
        rows = self.connection.execute("SELECT chunk_id FROM chunks WHERE file_id = ?", (file_id,))
        chunk_ids = [int(row["chunk_id"]) for row in rows]
        for chunk_id in chunk_ids:
            self.connection.execute("DELETE FROM embeddings WHERE chunk_id = ?", (chunk_id,))
        self.connection.execute("DELETE FROM chunks WHERE file_id = ?", (file_id,))
        self.connection.execute("DELETE FROM files WHERE file_id = ?", (file_id,))

    def index(
        self,
        root: str | Path,
        paths: Iterable[str | Path],
        *,
        exclude_globs: Sequence[str] | None = None,
        force: bool = False,
        scope: str = "",
    ) -> IndexReport:
        from ops.agents.workspace import IgnoreRules, Workspace

        project_root = Path(root).resolve()
        patterns = list(exclude_globs if exclude_globs is not None else self.config.exclude_globs)
        ignore_rules = IgnoreRules.from_root(project_root)
        normalized_scope = str(scope or "")
        report = IndexReport()
        seen: set[str] = set()
        for raw_path in paths:
            path = Path(raw_path)
            try:
                resolved = path.resolve()
            except OSError:
                report.files_skipped += 1
                report.skipped.append((str(path), "unresolvable_path"))
                continue
            if (
                not resolved.is_file()
                or not resolved.is_relative_to(project_root)
                or resolved.is_symlink()
            ):
                continue
            relative = resolved.relative_to(project_root).as_posix()
            if relative in seen:
                continue
            seen.add(relative)
            if any(part.startswith(".") for part in relative.split("/")):
                report.files_skipped += 1
                report.skipped.append((relative, "hidden_path"))
                continue
            if _ignored_by_rules(ignore_rules, relative) or Workspace.is_secret_path(relative):
                report.files_skipped += 1
                report.skipped.append((relative, "ignored_path"))
                continue
            if _is_excluded(resolved, project_root, patterns):
                report.files_skipped += 1
                report.skipped.append((relative, "excluded_path"))
                continue
            if resolved.suffix.lower() in BINARY_EXTENSIONS:
                report.files_skipped += 1
                report.skipped.append((relative, "binary_file"))
                continue
            try:
                stat = resolved.stat()
            except OSError:
                report.files_skipped += 1
                report.skipped.append((relative, "unreadable"))
                continue
            if stat.st_size > self.config.max_file_bytes:
                report.files_skipped += 1
                report.skipped.append((relative, "size_limit"))
                continue
            digest = self._file_hash(resolved)
            existing = self.connection.execute(
                "SELECT file_id, content_hash FROM files WHERE scope = ? AND rel_path = ?",
                (normalized_scope, relative),
            ).fetchone()
            if existing and existing["content_hash"] == digest and not force:
                continue
            if existing:
                self._delete_file(int(existing["file_id"]))
            cursor = self.connection.execute(
                "INSERT INTO files(scope, rel_path, abs_path, content_hash, mtime_ns, size_bytes, "
                "parse_status) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (
                    normalized_scope,
                    relative,
                    str(resolved),
                    digest,
                    stat.st_mtime_ns,
                    stat.st_size,
                    "ok",
                ),
            )
            file_id = int(cursor.lastrowid or 0)
            doc_id = f"{relative}:{digest[:8]}"
            chunks = extract_chunks(
                resolved,
                doc_id=doc_id,
                source="repo",
                max_chars=self.config.chunk_size,
                overlap=self.config.chunk_overlap,
                limit_chars=self.config.max_file_bytes,
            )
            for symbol in extract_symbols(resolved):
                body = f"{symbol.signature}\n{symbol.docstring}".strip()
                if not body:
                    continue
                from ops.context.builder import TextChunk

                chunks.append(
                    TextChunk(
                        chunk_id=f"{doc_id}:symbol:{symbol.start_line}:{symbol.name}",
                        doc_id=doc_id,
                        path=relative,
                        title=symbol.name,
                        text=body,
                        source="repo",
                        status="extracted",
                        line_start=symbol.start_line,
                        line_end=symbol.end_line,
                        token_estimate=count_tokens(body),
                        symbol_path=f"{relative}:{symbol.name}",
                    )
                )
            seen_hashes: set[str] = set()
            for chunk in chunks:
                content_hash = hashlib.sha256(chunk.text.encode("utf-8")).hexdigest()
                if content_hash in seen_hashes:
                    continue
                seen_hashes.add(content_hash)
                cursor = self.connection.execute(
                    "INSERT INTO chunks(file_id, scope, rel_path, language, symbol_path, title, "
                    "body, doc, start_line, end_line, token_count, content_hash, "
                    "source, status) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (
                        file_id,
                        normalized_scope,
                        relative,
                        Path(relative).suffix.lstrip(".") or "text",
                        getattr(chunk, "symbol_path", "") or "",
                        chunk.title,
                        chunk.text,
                        "",
                        chunk.line_start,
                        chunk.line_end,
                        chunk.token_estimate,
                        content_hash,
                        chunk.source,
                        chunk.status,
                    ),
                )
                chunk_id = int(cursor.lastrowid or 0)
                if self.config.use_embeddings:
                    self.connection.execute(
                        "INSERT INTO embeddings(chunk_id, model, vector) VALUES (?, ?, ?)",
                        (chunk_id, EMBEDDING_MODEL, pack_vector(hash_embedding(chunk.text))),
                    )
            report.files_indexed += 1
            report.chunks_indexed += len(chunks)
        self.connection.commit()
        return report

    def embedding_inputs(self, scope: str = "") -> list[tuple[int, str]]:
        rows = self.connection.execute(
            "SELECT chunk_id, body FROM chunks WHERE scope = ? ORDER BY chunk_id",
            (str(scope or ""),),
        ).fetchall()
        return [(int(row["chunk_id"]), str(row["body"])) for row in rows]

    def store_embeddings(
        self,
        scope: str,
        model: str,
        items: Sequence[tuple[int, Sequence[float]]],
    ) -> int:
        normalized = str(scope or "")
        dimensions: int | None = None
        for _, vector in items:
            if not vector:
                raise ValueError("embedding vector must not be empty")
            if dimensions is None:
                dimensions = len(vector)
            elif len(vector) != dimensions:
                raise ValueError("embedding dimensions must be consistent")
        stored = 0
        for chunk_id, vector in items:
            exists = self.connection.execute(
                "SELECT 1 FROM chunks WHERE chunk_id = ? AND scope = ?",
                (chunk_id, normalized),
            ).fetchone()
            if exists is None:
                continue
            self.connection.execute(
                "INSERT INTO embeddings(chunk_id, model, vector) VALUES (?, ?, ?) "
                "ON CONFLICT(chunk_id) DO UPDATE SET "
                "model = excluded.model, vector = excluded.vector",
                (chunk_id, model, pack_vector(vector)),
            )
            stored += 1
        self.connection.commit()
        return stored

    def semantic_search(
        self,
        query_vector: Sequence[float],
        *,
        top_k: int | None = None,
        scope: str = "",
        max_candidates: int = 5000,
    ) -> list[SearchResult]:
        if not query_vector:
            return []
        limit = top_k or self.config.top_k
        expected_bytes = len(query_vector) * 4
        rows = self.connection.execute(
            "SELECT c.chunk_id, c.rel_path, c.title, c.body, c.symbol_path, c.source, "
            "c.status, c.start_line, c.end_line, e.vector FROM embeddings e "
            "JOIN chunks c ON c.chunk_id = e.chunk_id "
            "WHERE c.scope = ? AND length(e.vector) = ? LIMIT ?",
            (str(scope or ""), expected_bytes, max(1, max_candidates)),
        ).fetchall()
        ranked: list[SearchResult] = []
        for row in rows:
            vector = unpack_vector(bytes(row["vector"]))
            if len(vector) != len(query_vector):
                continue
            similarity = cosine(query_vector, vector)
            ranked.append(
                SearchResult(
                    chunk_id=int(row["chunk_id"]),
                    path=str(row["rel_path"]),
                    title=str(row["title"]),
                    text=str(row["body"]),
                    symbol_path=str(row["symbol_path"]),
                    source=str(row["source"]),
                    status=str(row["status"]),
                    start_line=int(row["start_line"]),
                    end_line=int(row["end_line"]),
                    score=1.0 - similarity,
                )
            )
        ranked.sort(key=lambda item: (item.score, item.chunk_id))
        return ranked[:limit]

    def _blend_semantic(self, results: list[SearchResult], query_vector: Sequence[float]) -> None:
        for result in results:
            row = self.connection.execute(
                "SELECT vector FROM embeddings WHERE chunk_id = ?", (result.chunk_id,)
            ).fetchone()
            if row is None:
                continue
            vector = unpack_vector(bytes(row["vector"]))
            if len(vector) != len(query_vector):
                continue
            similarity = cosine(query_vector, vector)
            object.__setattr__(result, "score", result.score + (1.0 - similarity) * 2.0)

    def search(
        self,
        query: str,
        *,
        top_k: int | None = None,
        path_prefix: str | None = None,
        source: str | None = None,
        scope: str = "",
        query_vector: Sequence[float] | None = None,
    ) -> list[SearchResult]:
        if not self.fts_available:
            return (
                self.semantic_search(query_vector, top_k=top_k, scope=scope)
                if query_vector is not None
                else []
            )
        limit = top_k or self.config.top_k
        match = _fts_query(query)
        normalized_scope = str(scope or "")
        sql = (
            "SELECT c.chunk_id, c.rel_path, c.title, c.body, c.symbol_path, c.source, c.status, "
            "c.start_line, c.end_line, bm25(chunks_fts, 8.0, 6.0, 1.0, 2.0, 3.0) AS score "
            "FROM chunks_fts JOIN chunks c ON c.chunk_id = chunks_fts.rowid "
            "WHERE chunks_fts MATCH ? AND (? = '' OR c.rel_path LIKE ?) "
            "AND (? = '' OR c.source = ?) AND c.scope = ? "
            "ORDER BY score LIMIT ?"
        )
        prefix = f"{path_prefix}%" if path_prefix else ""
        rows = self.connection.execute(
            sql,
            (
                match,
                prefix,
                prefix,
                source or "",
                source or "",
                normalized_scope,
                max(1, limit * 4),
            ),
        ).fetchall()
        results = [
            SearchResult(
                chunk_id=int(row["chunk_id"]),
                path=str(row["rel_path"]),
                title=str(row["title"]),
                text=str(row["body"]),
                symbol_path=str(row["symbol_path"]),
                source=str(row["source"]),
                status=str(row["status"]),
                start_line=int(row["start_line"]),
                end_line=int(row["end_line"]),
                score=float(row["score"]),
            )
            for row in rows
        ]
        vector = query_vector
        if vector is None and self.config.use_embeddings and results:
            vector = hash_embedding(query)
        if vector is not None:
            self._blend_semantic(results, vector)
            semantic = self.semantic_search(vector, top_k=limit, scope=normalized_scope)
            merged: dict[int, SearchResult] = {item.chunk_id: item for item in results}
            for item in semantic:
                current = merged.get(item.chunk_id)
                if current is None or item.score < current.score:
                    merged[item.chunk_id] = item
            results = sorted(merged.values(), key=lambda item: (item.score, item.chunk_id))
        return results[:limit]

    def all_chunks(self, scope: str = "") -> list[SearchResult]:
        rows = self.connection.execute(
            "SELECT chunk_id, rel_path, title, body, symbol_path, source, status, "
            "start_line, end_line FROM chunks WHERE scope = ?",
            (str(scope or ""),),
        ).fetchall()
        return [
            SearchResult(
                chunk_id=int(row["chunk_id"]),
                path=str(row["rel_path"]),
                title=str(row["title"]),
                text=str(row["body"]),
                symbol_path=str(row["symbol_path"]),
                source=str(row["source"]),
                status=str(row["status"]),
                start_line=int(row["start_line"]),
                end_line=int(row["end_line"]),
                score=0.0,
            )
            for row in rows
        ]

    def top_symbols(self, limit: int = 20, scope: str = "") -> list[SearchResult]:
        rows = self.connection.execute(
            "SELECT chunk_id, rel_path, title, body, symbol_path, source, status, "
            "start_line, end_line FROM chunks WHERE symbol_path != '' AND scope = ? "
            "ORDER BY rel_path, start_line LIMIT ?",
            (str(scope or ""), limit),
        ).fetchall()
        return [
            SearchResult(
                chunk_id=int(row["chunk_id"]),
                path=str(row["rel_path"]),
                title=str(row["title"]),
                text=str(row["body"]),
                symbol_path=str(row["symbol_path"]),
                source=str(row["source"]),
                status=str(row["status"]),
                start_line=int(row["start_line"]),
                end_line=int(row["end_line"]),
                score=0.0,
            )
            for row in rows
        ]

    def stats(self, scope: str | None = None) -> dict[str, Any]:
        if scope is None:
            files = int(self.connection.execute("SELECT COUNT(*) FROM files").fetchone()[0])
            chunks = int(self.connection.execute("SELECT COUNT(*) FROM chunks").fetchone()[0])
            embeddings = int(
                self.connection.execute("SELECT COUNT(*) FROM embeddings").fetchone()[0]
            )
            model_rows = self.connection.execute(
                "SELECT DISTINCT model FROM embeddings ORDER BY model"
            ).fetchall()
        else:
            normalized = str(scope or "")
            files = int(
                self.connection.execute(
                    "SELECT COUNT(*) FROM files WHERE scope = ?", (normalized,)
                ).fetchone()[0]
            )
            chunks = int(
                self.connection.execute(
                    "SELECT COUNT(*) FROM chunks WHERE scope = ?", (normalized,)
                ).fetchone()[0]
            )
            embeddings = int(
                self.connection.execute(
                    "SELECT COUNT(*) FROM embeddings e JOIN chunks c ON c.chunk_id = e.chunk_id "
                    "WHERE c.scope = ?",
                    (normalized,),
                ).fetchone()[0]
            )
            model_rows = self.connection.execute(
                "SELECT DISTINCT e.model FROM embeddings e "
                "JOIN chunks c ON c.chunk_id = e.chunk_id "
                "WHERE c.scope = ? ORDER BY e.model",
                (normalized,),
            ).fetchall()
        models = [str(row[0]) for row in model_rows]
        return {
            "files": files,
            "chunks": chunks,
            "embeddings": embeddings,
            "fts5": self.fts_available,
            "embedding_model": (
                ",".join(models)
                if models
                else (EMBEDDING_MODEL if self.config.use_embeddings else "disabled")
            ),
            "embedding_models": models,
        }

    def delete_scope(self, scope: str) -> dict[str, int]:
        normalized = str(scope or "")
        rows = self.connection.execute(
            "SELECT file_id FROM files WHERE scope = ?", (normalized,)
        ).fetchall()
        files = len(rows)
        chunks = int(
            self.connection.execute(
                "SELECT COUNT(*) FROM chunks WHERE scope = ?", (normalized,)
            ).fetchone()[0]
        )
        for row in rows:
            self._delete_file(int(row["file_id"]))
        self.connection.commit()
        return {"files": files, "chunks": chunks}

    def close(self) -> None:
        self.connection.close()

    def __del__(self) -> None:
        try:
            self.close()
        except Exception:
            pass
