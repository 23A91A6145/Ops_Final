"""Local text extraction and structural chunking."""

from __future__ import annotations

import io
import re
import zlib
from pathlib import Path
from typing import Any
from xml.etree import ElementTree

from ops.uploads.extract import TEXT_EXTENSIONS

DEFAULT_CHARS = 3000
DEFAULT_OVERLAP = 200
CONTROL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
HEADING_RE = re.compile(r"^#{1,6}\s+(.+)$")
DEFINITION_RE = re.compile(
    r"^(?:export\s+(?:default\s+)?(?:async\s+)?function|(?:async\s+)?def|class|func|fn|"
    r"interface|type|struct|impl|const|var|let)\b"
)
PDF_STREAM_RE = re.compile(rb"stream\r?\n(.*?)\r?\nendstream", re.DOTALL)
PDF_STRING_RE = re.compile(rb"\((?:\\.|[^\\()])*\)")


def _line_start(text: str, offset: int, base: int) -> int:
    return base + text.count("\n", 0, offset)


def _split_text(text: str, max_chars: int, overlap: int) -> list[str]:
    if len(text) <= max_chars:
        return [text]
    pieces: list[str] = []
    start = 0
    step = max(1, max_chars - overlap)
    while start < len(text):
        end = min(len(text), start + max_chars)
        pieces.append(text[start:end])
        if end >= len(text):
            break
        start += step
    return pieces


def _make_chunks(
    path: Path,
    doc_id: str,
    source: str,
    sections: list[tuple[str, int, str]],
    *,
    status: str,
    max_chars: int,
    overlap: int,
) -> list[Any]:
    from ops.context.builder import TextChunk

    chunks: list[Any] = []
    index = 0
    for title, start_line, body in sections:
        for piece in _split_text(body, max_chars, overlap):
            if not piece.strip():
                continue
            offset = body.find(piece)
            chunks.append(
                TextChunk(
                    chunk_id=f"{doc_id}:{index}",
                    doc_id=doc_id,
                    path=path.as_posix(),
                    title=title,
                    text=piece,
                    source=source,
                    status=status,
                    line_start=_line_start(body, max(0, offset), start_line),
                    line_end=_line_start(body, max(0, offset) + len(piece), start_line),
                    token_estimate=max(1, len(piece) // 4),
                )
            )
            index += 1
    return chunks


def _structural_sections(text: str, path: Path, limit_chars: int) -> list[tuple[str, int, str]]:
    lines = text.splitlines()
    boundaries = [0]
    for number, line in enumerate(lines[1:], start=1):
        stripped = line.strip()
        if HEADING_RE.match(stripped) or DEFINITION_RE.match(stripped):
            boundaries.append(number)
    boundaries.append(len(lines))
    sections: list[tuple[str, int, str]] = []
    for number in range(len(boundaries) - 1):
        start = boundaries[number]
        end = boundaries[number + 1]
        if start >= end:
            continue
        body = "\n".join(lines[start:end])[:limit_chars]
        first = lines[start].strip()
        heading = HEADING_RE.match(first)
        title = heading.group(1) if heading else first[:80] or path.name
        sections.append((title, start + 1, body))
    if not sections and lines:
        sections.append((path.name, 1, "\n".join(lines)[:limit_chars]))
    return sections


def _extract_docx(data: bytes) -> tuple[str, str]:
    namespace = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
    try:
        from zipfile import BadZipFile, ZipFile

        with ZipFile(io.BytesIO(data)) as archive:
            with archive.open("word/document.xml") as member:
                raw = member.read(5_000_001)
        if len(raw) > 5_000_000:
            return "", "unreadable"
        upper = raw.upper()
        if b"<!DOCTYPE" in upper or b"<!ENTITY" in upper:
            return "", "unreadable"
        root = ElementTree.fromstring(raw)
        paragraphs = []
        for paragraph in root.iter(f"{namespace}p"):
            text = "".join(node.text or "" for node in paragraph.iter(f"{namespace}t"))
            if text.strip():
                paragraphs.append(text)
        return "\n".join(paragraphs), "extracted"
    except (BadZipFile, KeyError, ElementTree.ParseError, OSError):
        return "", "unreadable"


def _extract_pdf(data: bytes) -> tuple[str, str]:
    pieces: list[str] = []
    for match in PDF_STREAM_RE.finditer(data):
        raw = match.group(1)
        try:
            raw = zlib.decompress(raw)
        except zlib.error:
            pass
        for string_match in PDF_STRING_RE.finditer(raw):
            token_bytes = string_match.group(0)[1:-1]
            token = (
                token_bytes.replace(rb"\(", b"(")
                .replace(rb"\)", b")")
                .replace(rb"\\", b"\\")
                .decode("latin-1")
            )
            if token.strip():
                pieces.append(token)
    if not pieces:
        return "", "unreadable"
    return "\n".join(pieces), "degraded"


def extract_chunks(
    path: str | Path,
    *,
    doc_id: str,
    source: str = "upload",
    max_chars: int = DEFAULT_CHARS,
    overlap: int = DEFAULT_OVERLAP,
    limit_chars: int = 1_000_000,
) -> list[Any]:
    file_path = Path(path)
    if not file_path.is_file():
        return []
    extension = file_path.suffix.lower()
    data = file_path.read_bytes()[:limit_chars]
    status = "extracted"
    if extension in TEXT_EXTENSIONS or extension in {".log", ".ini", ".cfg"}:
        text = data.decode("utf-8", errors="replace")
    elif extension == ".docx":
        text, status = _extract_docx(data)
    elif extension == ".pdf":
        text, status = _extract_pdf(data)
    else:
        return []
    text = CONTROL_RE.sub(" ", text)[:limit_chars]
    if not text.strip():
        return []
    sections = _structural_sections(text, file_path, limit_chars)
    return _make_chunks(
        file_path,
        doc_id,
        source,
        sections,
        status=status,
        max_chars=max_chars,
        overlap=overlap,
    )
