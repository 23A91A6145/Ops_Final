"""Safe symbol extraction from source files."""

from __future__ import annotations

import ast
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

DEFINITION_PATTERNS: dict[str, re.Pattern[str]] = {
    ".js": re.compile(
        r"^(?:export\s+)?(?:default\s+)?(?:async\s+)?function\s+([A-Za-z_$][\w$]*)|"
        r"^(?:export\s+)?class\s+([A-Za-z_$][\w$]*)|"
        r"^(?:export\s+)?(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*="
    ),
    ".ts": re.compile(
        r"^(?:export\s+)?(?:default\s+)?(?:async\s+)?function\s+([A-Za-z_$][\w$]*)|"
        r"^(?:export\s+)?(?:declare\s+)?(?:class|interface|type|enum)\s+([A-Za-z_$][\w$]*)|"
        r"^(?:export\s+)?(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*="
    ),
    ".go": re.compile(r"^(?:func|type)\s+([A-Za-z_][\w]*)"),
    ".rs": re.compile(r"^(?:pub\s+)?(?:fn|struct|enum|trait|impl)\s+([A-Za-z_][\w]*)"),
}


@dataclass(frozen=True)
class Symbol:
    path: str
    name: str
    kind: str
    start_line: int
    end_line: int
    signature: str
    docstring: str
    language: str
    source: str = "repo"

    def as_dict(self) -> dict[str, Any]:
        return {
            "path": self.path,
            "name": self.name,
            "kind": self.kind,
            "start_line": self.start_line,
            "end_line": self.end_line,
            "signature": self.signature,
            "language": self.language,
            "source": self.source,
        }


def _python_symbols(path: Path, source: str) -> list[Symbol]:
    text = path.read_text(encoding="utf-8", errors="replace")
    tree = ast.parse(text, filename=str(path))
    results: list[Symbol] = []
    lines = text.splitlines()
    for node in ast.walk(tree):
        if not isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        if isinstance(node, ast.Module):
            continue
        kind = "class" if isinstance(node, ast.ClassDef) else "function"
        start = int(getattr(node, "lineno", 1))
        end = int(getattr(node, "end_lineno", start))
        signature = lines[start - 1].strip() if start <= len(lines) else ""
        results.append(
            Symbol(
                path=path.as_posix(),
                name=node.name,
                kind=kind,
                start_line=start,
                end_line=end,
                signature=signature,
                docstring=ast.get_docstring(node) or "",
                language="python",
                source=source,
            )
        )
    return results


def _pattern_symbols(path: Path, source: str) -> list[Symbol]:
    pattern = DEFINITION_PATTERNS.get(path.suffix.lower())
    if pattern is None:
        return []
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    language = {
        ".js": "javascript",
        ".ts": "typescript",
        ".go": "go",
        ".rs": "rust",
    }[path.suffix.lower()]
    results: list[Symbol] = []
    for number, line in enumerate(lines, start=1):
        match = pattern.match(line)
        if not match:
            continue
        name = next((group for group in match.groups() if group), None)
        if not name:
            continue
        is_class = re.search(r"\b(class|interface|type|struct|enum|trait|impl)\b", line)
        kind = "class" if is_class else "function"
        results.append(
            Symbol(
                path=path.as_posix(),
                name=name,
                kind=kind,
                start_line=number,
                end_line=number,
                signature=line.strip(),
                docstring="",
                language=language,
                source=source,
            )
        )
    return results


def extract_symbols(path: str | Path, *, source: str = "repo") -> list[Symbol]:
    file_path = Path(path)
    if not file_path.is_file():
        return []
    if file_path.suffix.lower() == ".py":
        try:
            return _python_symbols(file_path, source)
        except SyntaxError:
            return []
    return _pattern_symbols(file_path, source)
