from __future__ import annotations

import io
import zipfile
from pathlib import Path

import pytest

from ops.hub.ingest.news import ingest_news
from ops.hub.sources import SourceDef
from ops.hub.store import DataHubStore
from ops.uploads.text import _extract_docx


def test_news_ingest_rejects_xml_doctype_and_entity(tmp_path: Path) -> None:
    store = DataHubStore(tmp_path / "hub.db")
    source = SourceDef(
        source_id="evil-rss",
        source_type="official_rss",
        title="Evil RSS",
        url="https://example.test/rss.xml",
    )
    malicious = tmp_path / "evil.xml"
    malicious.write_bytes(
        b'<?xml version="1.0"?>'
        b'<!DOCTYPE rss [<!ENTITY lol "lol">]>'
        b"<rss><channel><item><title>&lol;</title></item></channel></rss>"
    )
    with pytest.raises(ValueError, match="DTD|ENTITY"):
        ingest_news(store, malicious, source)


def test_docx_extract_rejects_xml_doctype_and_oversized_xml() -> None:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr(
            "word/document.xml",
            '<?xml version="1.0"?><!DOCTYPE w [<!ENTITY x "boom">]><w:document/>',
        )
    text, status = _extract_docx(buf.getvalue())
    assert text == ""
    assert status == "unreadable"

    big_buf = io.BytesIO()
    with zipfile.ZipFile(big_buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("word/document.xml", "<w:document>" + ("a" * 6_000_000) + "</w:document>")
    text2, status2 = _extract_docx(big_buf.getvalue())
    assert text2 == ""
    assert status2 == "unreadable"
