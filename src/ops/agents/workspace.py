"""Safe, project-rooted file tools for the coding agent and Studio workbench."""

from __future__ import annotations

import difflib
import fnmatch
import hashlib
import os
import re
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

DEFAULT_MAX_READ_BYTES = 400_000
DEFAULT_MAX_WRITE_BYTES = 1_000_000
DEFAULT_MAX_DOWNLOAD_BYTES = 5_000_000
DEFAULT_MAX_TREE_ENTRIES = 500
DEFAULT_MAX_SEARCH_RESULTS = 100

PROTECTED_PARTS = {".git", ".hg", ".svn"}

IGNORE_FILES = (".gitignore", ".opsignore")
MAX_IGNORE_BYTES = 100_000
MAX_IGNORE_PATTERNS = 1000

SKIP_DIRS = {
    ".git",
    ".hg",
    ".svn",
    ".venv",
    "venv",
    "env",
    "node_modules",
    "__pycache__",
    ".mypy_cache",
    ".ruff_cache",
    ".pytest_cache",
    ".tox",
    ".nox",
    "dist",
    "build",
    ".ops",
    ".idea",
    ".vscode",
    "target",
    "coverage",
    ".next",
}

TEXT_SUFFIXES = {
    ".py",
    ".pyi",
    ".js",
    ".mjs",
    ".cjs",
    ".ts",
    ".tsx",
    ".jsx",
    ".json",
    ".jsonc",
    ".yaml",
    ".yml",
    ".toml",
    ".ini",
    ".cfg",
    ".md",
    ".txt",
    ".rst",
    ".css",
    ".scss",
    ".html",
    ".htm",
    ".xml",
    ".svg",
    ".sh",
    ".bash",
    ".zsh",
    ".sql",
    ".go",
    ".rs",
    ".java",
    ".kt",
    ".c",
    ".h",
    ".cpp",
    ".hpp",
    ".rb",
    ".php",
    ".env.example",
    ".gitignore",
    ".dockerignore",
    ".editorconfig",
}

SECRET_NAMES = {
    ".env",
    ".env.local",
    ".env.production",
    ".env.development",
    "id_rsa",
    "id_ed25519",
    "id_dsa",
    "id_ecdsa",
    ".pgpass",
    ".netrc",
    "credentials",
    "credentials.json",
    "secrets.yaml",
    "secrets.yml",
}

SECRET_SUFFIXES = {".pem", ".key", ".p12", ".pfx", ".keystore", ".jks"}

BINARY_SUFFIXES = {
    ".png",
    ".jpg",
    ".jpeg",
    ".gif",
    ".webp",
    ".ico",
    ".pdf",
    ".zip",
    ".tar",
    ".gz",
    ".tgz",
    ".bz2",
    ".xz",
    ".7z",
    ".rar",
    ".docx",
    ".xlsx",
    ".pptx",
    ".exe",
    ".dll",
    ".so",
    ".dylib",
    ".bin",
    ".wasm",
    ".pyc",
    ".class",
    ".jar",
    ".sqlite",
    ".db",
}

_BINARY_SNIFF = re.compile(rb"[\x00-\x08\x0b\x0c\x0e-\x1f]")


class WorkspaceError(ValueError):
    """A rejected or invalid workspace operation."""


def _normalize_expected(expected_sha256: str | None) -> str | None:
    """Normalize an expected digest, rejecting malformed non-empty values."""
    if expected_sha256 is None:
        return None
    normalized = expected_sha256.strip().lower()
    if normalized and (
        len(normalized) != 64 or any(char not in "0123456789abcdef" for char in normalized)
    ):
        raise WorkspaceError("expected_sha256 must be a 64-character hex digest or empty")
    return normalized


class WorkspaceConflictError(WorkspaceError):
    """A file changed since the caller last read it."""

    def __init__(
        self,
        message: str,
        *,
        expected_sha256: str,
        current_sha256: str,
        current_exists: bool,
    ) -> None:
        super().__init__(message)
        self.expected_sha256 = expected_sha256
        self.current_sha256 = current_sha256
        self.current_exists = current_exists

    def as_dict(self) -> dict[str, object]:
        return {
            "expected_sha256": self.expected_sha256,
            "current_sha256": self.current_sha256,
            "current_exists": self.current_exists,
        }


@dataclass(frozen=True)
class IgnoreRule:
    pattern: str
    negated: bool = False
    dir_only: bool = False
    anchored: bool = False


class IgnoreRules:
    """Small, deterministic subset of gitignore/.opsignore pattern matching."""

    def __init__(self, rules: list[IgnoreRule] | None = None) -> None:
        self.rules = list(rules or [])

    @classmethod
    def from_root(cls, root: Path) -> IgnoreRules:
        rules: list[IgnoreRule] = []
        for name in IGNORE_FILES:
            path = root / name
            try:
                if not path.is_file() or path.stat().st_size > MAX_IGNORE_BYTES:
                    continue
                text = path.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            for raw in text.splitlines():
                if len(rules) >= MAX_IGNORE_PATTERNS:
                    break
                line = raw.strip()
                if not line or line.startswith("#"):
                    continue
                negated = line.startswith("!")
                if negated:
                    line = line[1:]
                dir_only = line.endswith("/")
                line = line.rstrip("/")
                anchored = line.startswith("/")
                line = line.lstrip("/")
                if line:
                    rules.append(IgnoreRule(line, negated, dir_only, anchored))
        return cls(rules)

    @staticmethod
    def _one(rule: IgnoreRule, relative: str, is_dir: bool) -> bool:
        if rule.dir_only and not is_dir:
            return False
        rel = relative.strip("/")
        pattern = rule.pattern
        if "/" not in pattern:
            name = rel.rsplit("/", 1)[-1]
            if rule.dir_only:
                return any(fnmatch.fnmatchcase(part, pattern) for part in rel.split("/"))
            return fnmatch.fnmatchcase(name, pattern)
        candidates = [rel]
        if not rule.anchored:
            candidates.append(rel.lstrip("./"))
        if pattern.startswith("**/"):
            candidates.append(pattern[3:])
        return any(
            fnmatch.fnmatchcase(candidate, pattern)
            or fnmatch.fnmatchcase(candidate, pattern + "/**")
            for candidate in candidates
        )

    def matches(self, relative: str, *, is_dir: bool = False) -> bool:
        rel = relative.strip("/")
        if rel in {"", "."}:
            return False
        ignored = False
        for rule in self.rules:
            if self._one(rule, rel, is_dir):
                ignored = not rule.negated
        return ignored


@dataclass(frozen=True)
class WorkspaceChange:
    path: str
    action: str
    diff: str = ""
    before_sha256: str = ""
    after_sha256: str = ""
    before_exists: bool = False
    before_text: str = field(default="", repr=False, compare=False)

    def as_dict(self) -> dict[str, object]:
        return {
            "path": self.path,
            "action": self.action,
            "diff": self.diff,
            "before_sha256": self.before_sha256,
            "after_sha256": self.after_sha256,
            "before_exists": self.before_exists,
        }


@dataclass(frozen=True)
class FileEntry:
    path: str
    size: int
    is_dir: bool = False

    def as_dict(self) -> dict[str, object]:
        return {"path": self.path, "size": self.size, "is_dir": self.is_dir}


@dataclass
class SearchHit:
    path: str
    line: int
    text: str

    def as_dict(self) -> dict[str, object]:
        return {"path": self.path, "line": self.line, "text": self.text}


@dataclass
class Workspace:
    """Guard every path against escaping the project root."""

    root: Path
    max_read_bytes: int = DEFAULT_MAX_READ_BYTES
    max_write_bytes: int = DEFAULT_MAX_WRITE_BYTES
    max_download_bytes: int = DEFAULT_MAX_DOWNLOAD_BYTES
    max_tree_entries: int = DEFAULT_MAX_TREE_ENTRIES
    max_search_results: int = DEFAULT_MAX_SEARCH_RESULTS
    extra_skips: set[str] = field(default_factory=set)
    _ignore_rules: IgnoreRules = field(init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        self.root = Path(self.root).expanduser().resolve()
        if not self.root.exists():
            raise WorkspaceError("project root does not exist")
        if not self.root.is_dir():
            raise WorkspaceError("project root is not a directory")
        self._ignore_rules = IgnoreRules.from_root(self.root)

    @property
    def skips(self) -> set[str]:
        return SKIP_DIRS | self.extra_skips

    @staticmethod
    def is_secret_path(relative: str) -> bool:
        name = Path(relative).name.lower()
        return name in SECRET_NAMES or Path(relative).suffix.lower() in SECRET_SUFFIXES

    def resolve(self, relative: str, *, must_exist: bool = False) -> Path:
        text = str(relative or ".").strip()
        if "\x00" in text:
            raise WorkspaceError("path contains a null byte")
        if text.startswith("~"):
            raise WorkspaceError("home-relative paths are not allowed")
        candidate = Path(text)
        if any(part in PROTECTED_PARTS for part in candidate.parts):
            raise WorkspaceError("repository metadata paths are not allowed")
        if candidate.is_absolute():
            raise WorkspaceError("absolute paths are not allowed")
        if any(part == ".." for part in candidate.parts):
            raise WorkspaceError("path traversal is not allowed")
        target = (self.root / candidate).resolve()
        if target != self.root and not target.is_relative_to(self.root):
            raise WorkspaceError("path escapes the project root")
        if must_exist and not target.exists():
            raise WorkspaceError(f"path does not exist: {text}")
        return target

    def relative(self, target: Path) -> str:
        return target.relative_to(self.root).as_posix() or "."

    def is_ignored(self, relative: str, *, is_dir: bool = False) -> bool:
        return self._ignore_rules.matches(relative, is_dir=is_dir)

    def tree(self, relative: str = ".", *, depth: int = 2) -> list[FileEntry]:
        base = self.resolve(relative)
        if base.is_file():
            return [FileEntry(self.relative(base), base.stat().st_size)]
        if not base.is_dir():
            raise WorkspaceError("not a file or directory")
        base_depth = len(base.relative_to(self.root).parts)
        entries: list[FileEntry] = []
        for current, dirnames, filenames in os.walk(base):
            current_path = Path(current)
            current_depth = len(current_path.relative_to(self.root).parts) - base_depth
            dirnames[:] = sorted(
                name
                for name in dirnames
                if name not in self.skips
                and not name.startswith(".")
                and not self.is_ignored(self.relative(current_path / name), is_dir=True)
            )
            if current_depth >= depth:
                dirnames[:] = []
            for name in dirnames:
                child = current_path / name
                entries.append(FileEntry(self.relative(child) + "/", 0, True))
            for name in sorted(filenames):
                if name.startswith("."):
                    continue
                child = current_path / name
                if self.is_ignored(self.relative(child)):
                    continue
                try:
                    size = child.stat().st_size
                except OSError:
                    continue
                entries.append(FileEntry(self.relative(child), size, False))
                if len(entries) >= self.max_tree_entries:
                    return entries
        return entries

    def read(self, relative: str) -> dict[str, object]:
        target = self.resolve(relative, must_exist=True)
        if target.is_dir():
            raise WorkspaceError("path is a directory")
        rel = self.relative(target)
        if self.is_secret_path(rel):
            raise WorkspaceError("secret-bearing files cannot be read by the agent")
        size = target.stat().st_size
        with target.open("rb") as handle:
            raw = handle.read(self.max_read_bytes + 1)
        truncated = len(raw) > self.max_read_bytes
        raw = raw[: self.max_read_bytes]
        binary = bool(_BINARY_SNIFF.search(raw[:4096]))
        content = "" if binary else raw.decode("utf-8", errors="replace")
        digest_source = raw if binary else content.encode("utf-8")
        return {
            "path": rel,
            "size": size,
            "binary": binary,
            "truncated": truncated,
            "sha256": hashlib.sha256(digest_source).hexdigest(),
            "content": content,
        }

    def download(self, relative: str) -> tuple[str, bytes, str]:
        target = self.resolve(relative, must_exist=True)
        if target.is_dir():
            raise WorkspaceError("path is a directory")
        rel = self.relative(target)
        if self.is_secret_path(rel):
            raise WorkspaceError("secret-bearing files cannot be downloaded by the agent")
        size = target.stat().st_size
        if size > self.max_download_bytes:
            raise WorkspaceError("file exceeds the download limit")
        with target.open("rb") as handle:
            raw = handle.read(self.max_download_bytes + 1)
        if len(raw) > self.max_download_bytes:
            raise WorkspaceError("file exceeds the download limit")
        return rel, raw, hashlib.sha256(raw).hexdigest()

    def _prepare_write(
        self, relative: str, content: str
    ) -> tuple[Path, str, bytes, str, str, bool]:
        target = self.resolve(relative)
        rel = self.relative(target)
        if self.is_secret_path(rel):
            raise WorkspaceError("secret-bearing files cannot be written by the agent")
        if target.suffix.lower() in BINARY_SUFFIXES:
            raise WorkspaceError("binary files cannot be written by the agent")
        if "\x00" in content:
            raise WorkspaceError("binary content cannot be written by the agent")
        if target.exists() and target.is_dir():
            raise WorkspaceError("path is a directory")
        if target.exists():
            try:
                with target.open("rb") as handle:
                    if _BINARY_SNIFF.search(handle.read(4096)):
                        raise WorkspaceError("binary files cannot be overwritten by the agent")
            except OSError as exc:
                raise WorkspaceError(f"cannot inspect target file: {exc}") from exc
        data = content.encode("utf-8")
        if len(data) > self.max_write_bytes:
            raise WorkspaceError("content exceeds the write limit")
        before_exists = target.exists()
        if before_exists:
            try:
                before = target.read_text(encoding="utf-8")
            except UnicodeDecodeError as exc:
                raise WorkspaceError("existing file is not UTF-8 text") from exc
        else:
            before = ""
        before_hash = hashlib.sha256(before.encode("utf-8")).hexdigest() if before_exists else ""
        return target, rel, data, before, before_hash, before_exists

    def preview_write(
        self, relative: str, content: str, *, expected_sha256: str | None = None
    ) -> WorkspaceChange:
        """Validate and diff a write without touching the filesystem."""
        _target, rel, data, before, before_hash, before_exists = self._prepare_write(
            relative, content
        )
        self._check_expected(rel, expected_sha256)
        return WorkspaceChange(
            path=rel,
            action="write",
            diff=self._diff(rel, before, content),
            before_sha256=before_hash,
            after_sha256=hashlib.sha256(data).hexdigest(),
            before_exists=before_exists,
            before_text=before,
        )

    def _check_expected(self, relative: str, expected_sha256: str | None) -> None:
        normalized = _normalize_expected(expected_sha256)
        if normalized is None:
            return
        exists, current_sha256 = self.sha256(relative)
        expected_exists = bool(normalized)
        if exists != expected_exists or current_sha256 != normalized:
            raise WorkspaceConflictError(
                "file changed since it was read; reload before saving",
                expected_sha256=normalized,
                current_sha256=current_sha256,
                current_exists=exists,
            )

    def write(
        self,
        relative: str,
        content: str,
        *,
        expected_sha256: str | None = None,
    ) -> WorkspaceChange:
        target, rel, data, before, before_hash, before_exists = self._prepare_write(
            relative, content
        )
        self._check_expected(rel, expected_sha256)
        target.parent.mkdir(parents=True, exist_ok=True)
        handle = tempfile.NamedTemporaryFile(
            "w",
            encoding="utf-8",
            dir=target.parent,
            prefix=f".{target.name}.",
            suffix=".tmp",
            delete=False,
        )
        try:
            with handle:
                handle.write(content)
            os.replace(handle.name, target)
        finally:
            if os.path.exists(handle.name):
                os.unlink(handle.name)
        return WorkspaceChange(
            path=rel,
            action="write",
            diff=self._diff(rel, before, content),
            before_sha256=before_hash,
            after_sha256=hashlib.sha256(data).hexdigest(),
            before_exists=before_exists,
            before_text=before,
        )

    def preview_replace(
        self,
        relative: str,
        old: str,
        new: str,
        *,
        count: int = 1,
        expected_sha256: str | None = None,
    ) -> WorkspaceChange:
        """Validate and diff a replacement without touching the filesystem."""
        if not old:
            raise WorkspaceError("old text must not be empty")
        target = self.resolve(relative, must_exist=True)
        rel = self.relative(target)
        if self.is_secret_path(rel):
            raise WorkspaceError("secret-bearing files cannot be written by the agent")
        self._check_expected(rel, expected_sha256)
        before = target.read_text(encoding="utf-8", errors="replace")
        occurrences = before.count(old)
        if occurrences == 0:
            raise WorkspaceError(f"old text not found in {rel}")
        if count > 0 and occurrences > count:
            raise WorkspaceError(f"old text is ambiguous in {rel} ({occurrences} matches)")
        after = before.replace(old, new, count if count > 0 else -1)
        before_hash = hashlib.sha256(before.encode("utf-8")).hexdigest()
        return WorkspaceChange(
            path=rel,
            action="write",
            diff=self._diff(rel, before, after),
            before_sha256=before_hash,
            after_sha256=hashlib.sha256(after.encode("utf-8")).hexdigest(),
            before_exists=True,
            before_text=before,
        )

    def replace(
        self,
        relative: str,
        old: str,
        new: str,
        *,
        count: int = 1,
        expected_sha256: str | None = None,
    ) -> WorkspaceChange:
        if not old:
            raise WorkspaceError("old text must not be empty")
        target = self.resolve(relative, must_exist=True)
        rel = self.relative(target)
        if self.is_secret_path(rel):
            raise WorkspaceError("secret-bearing files cannot be written by the agent")
        self._check_expected(rel, expected_sha256)
        before = target.read_text(encoding="utf-8", errors="replace")
        occurrences = before.count(old)
        if occurrences == 0:
            raise WorkspaceError(f"old text not found in {rel}")
        if count > 0 and occurrences > count:
            raise WorkspaceError(f"old text is ambiguous in {rel} ({occurrences} matches)")
        after = before.replace(old, new, count if count > 0 else -1)
        return self.write(rel, after, expected_sha256=expected_sha256)

    def sha256(self, relative: str) -> tuple[bool, str]:
        target = self.resolve(relative)
        rel = self.relative(target)
        if self.is_secret_path(rel):
            raise WorkspaceError("secret-bearing files cannot be read by the agent")
        if not target.exists():
            return False, ""
        if target.is_dir():
            raise WorkspaceError("path is a directory")
        digest = hashlib.sha256()
        with target.open("rb") as handle:
            for chunk in iter(lambda: handle.read(65_536), b""):
                digest.update(chunk)
        return True, digest.hexdigest()

    def preview_remove(
        self,
        relative: str,
        *,
        expected_sha256: str | None = None,
    ) -> WorkspaceChange:
        """Validate a removal and return its diff without touching the filesystem."""
        target = self.resolve(relative, must_exist=True)
        rel = self.relative(target)
        if self.is_secret_path(rel):
            raise WorkspaceError("secret-bearing files cannot be removed by the agent")
        if target.is_dir():
            raise WorkspaceError("path is a directory")
        with target.open("rb") as handle:
            if _BINARY_SNIFF.search(handle.read(4096)):
                raise WorkspaceError("binary files cannot be removed by the agent")
        self._check_expected(rel, expected_sha256)
        try:
            before = target.read_text(encoding="utf-8")
        except UnicodeDecodeError as exc:
            raise WorkspaceError("file is not UTF-8 text") from exc
        return WorkspaceChange(
            path=rel,
            action="delete",
            diff=self._diff(rel, before, ""),
            before_sha256=hashlib.sha256(before.encode("utf-8")).hexdigest(),
            after_sha256="",
            before_exists=True,
            before_text=before,
        )

    def remove(
        self,
        relative: str,
        *,
        expected_sha256: str | None = None,
    ) -> WorkspaceChange:
        target = self.resolve(relative, must_exist=True)
        rel = self.relative(target)
        if self.is_secret_path(rel):
            raise WorkspaceError("secret-bearing files cannot be removed by the agent")
        if target.is_dir():
            raise WorkspaceError("path is a directory")
        with target.open("rb") as handle:
            if _BINARY_SNIFF.search(handle.read(4096)):
                raise WorkspaceError("binary files cannot be removed by the agent")
        self._check_expected(rel, expected_sha256)
        try:
            before = target.read_text(encoding="utf-8")
        except UnicodeDecodeError as exc:
            raise WorkspaceError("file is not UTF-8 text") from exc
        before_hash = hashlib.sha256(before.encode("utf-8")).hexdigest()
        target.unlink()
        return WorkspaceChange(
            path=rel,
            action="delete",
            diff=self._diff(rel, before, ""),
            before_sha256=before_hash,
            after_sha256="",
            before_exists=True,
            before_text=before,
        )

    def search(
        self,
        query: str,
        relative: str = ".",
        *,
        max_results: int | None = None,
    ) -> list[SearchHit]:
        needle = str(query or "").strip()
        if not needle:
            raise WorkspaceError("search query is empty")
        limit = max_results or self.max_search_results
        base = self.resolve(relative)
        files = [base] if base.is_file() else []
        if base.is_dir():
            for current, dirnames, filenames in os.walk(base):
                current_path = Path(current)
                dirnames[:] = sorted(
                    name
                    for name in dirnames
                    if name not in self.skips
                    and not name.startswith(".")
                    and not self.is_ignored(self.relative(current_path / name), is_dir=True)
                )
                for name in sorted(filenames):
                    if name.startswith("."):
                        continue
                    candidate = current_path / name
                    if self.is_ignored(self.relative(candidate)):
                        continue
                    if candidate.suffix.lower() not in TEXT_SUFFIXES and name not in TEXT_SUFFIXES:
                        continue
                    files.append(candidate)
        hits: list[SearchHit] = []
        for path in files:
            rel = self.relative(path)
            if self.is_secret_path(rel):
                continue
            try:
                if path.stat().st_size > self.max_read_bytes:
                    continue
                text = path.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            for number, line in enumerate(text.splitlines(), start=1):
                if needle.lower() in line.lower():
                    hits.append(SearchHit(rel, number, line.strip()[:240]))
                    if len(hits) >= limit:
                        return hits
        return hits

    @staticmethod
    def _diff(relative: str, before: str, after: str) -> str:
        if before == after:
            return ""
        lines = difflib.unified_diff(
            before.splitlines(keepends=True),
            after.splitlines(keepends=True),
            fromfile=f"a/{relative}",
            tofile=f"b/{relative}",
            n=3,
        )
        return "".join(lines)
