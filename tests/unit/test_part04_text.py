from __future__ import annotations

import zipfile
from pathlib import Path

from ops.uploads.text import extract_chunks


def test_native_text_chunks_are_tagged_as_upload(tmp_path: Path) -> None:
    path = tmp_path / "README.md"
    path.write_text(
        "# Project\n\nFirst section.\n\n## Detail\n\nretry logic here\n",
        encoding="utf-8",
    )
    chunks = extract_chunks(path, doc_id="doc1", source="upload")
    assert chunks
    assert all(chunk.source == "upload" for chunk in chunks)
    assert any("Project" in chunk.title for chunk in chunks)
    assert any("retry logic" in chunk.text for chunk in chunks)


def test_csv_json_yaml_and_code_are_extracted_with_metadata(tmp_path: Path) -> None:
    files = {
        "data.csv": "name,value\nquota,7\n",
        "config.json": '{"mode":"local"}\n',
        "config.yaml": "mode: local\n",
        "app.py": "def build():\n    return 1\n",
    }
    for name, content in files.items():
        (tmp_path / name).write_text(content, encoding="utf-8")
    for name in files:
        chunks = extract_chunks(tmp_path / name, doc_id=name, source="upload")
        assert chunks
        assert chunks[0].source == "upload"
        assert chunks[0].line_start >= 1


def test_docx_text_is_extracted_from_ooxml_without_optional_deps(tmp_path: Path) -> None:
    path = tmp_path / "notes.docx"
    xml = (
        '<?xml version="1.0"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        "<w:body><w:p><w:r><w:t>Hello DOCX</w:t></w:r></w:p></w:body></w:document>"
    )
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("word/document.xml", xml)
    chunks = extract_chunks(path, doc_id="doc1", source="upload")
    assert any("Hello DOCX" in chunk.text for chunk in chunks)


def test_simple_pdf_text_is_extracted_with_optional_degraded_status(tmp_path: Path) -> None:
    path = tmp_path / "notes.pdf"
    stream = b"BT /F1 12 Tf 72 720 Td (Hello PDF) Tj ET"
    payload = (
        b"%PDF-1.4\n"
        b"1 0 obj << /Type /Catalog >> endobj\n"
        b"2 0 obj << /Length "
        + str(len(stream)).encode("ascii")
        + b" >>\nstream\n"
        + stream
        + b"\nendstream\nendobj\n%%EOF\n"
    )
    path.write_bytes(payload)
    chunks = extract_chunks(path, doc_id="doc1", source="upload")
    assert any("Hello PDF" in chunk.text for chunk in chunks)
    assert any(chunk.status == "degraded" for chunk in chunks)


def test_images_are_skipped_with_reason(tmp_path: Path) -> None:
    path = tmp_path / "image.png"
    path.write_bytes(b"\x89PNG\r\n\x1a\nnot-text")
    chunks = extract_chunks(path, doc_id="img", source="upload")
    assert chunks == []
