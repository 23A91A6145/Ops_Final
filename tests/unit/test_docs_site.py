"""Tests for the stdlib docs-site builder (PART_12)."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _load_builder():
    spec = importlib.util.spec_from_file_location(
        "build_docs_site", ROOT / "scripts" / "build_docs_site.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def test_every_nav_source_exists() -> None:
    builder = _load_builder()
    for _, pages in builder.NAV:
        for page in pages:
            if page.source is not None:
                assert page.source.is_file(), f"missing source for {page.slug}: {page.source}"


def test_render_markdown_handles_core_blocks() -> None:
    builder = _load_builder()
    markdown = (
        "# Title\n\n"
        "Some `code` and **bold** text.\n\n"
        "| A | B |\n|---|---|\n| 1 | 2 |\n\n"
        "```bash\nops status\n```\n\n"
        "- one\n- two\n"
    )
    html = builder.render_markdown(markdown, {"index"})
    assert "<h1>Title</h1>" in html
    assert "<code>code</code>" in html
    assert "<strong>bold</strong>" in html
    assert "<table>" in html and "<td>1</td>" in html
    assert "<pre><code>ops status</code></pre>" in html
    assert html.count("<li>") == 2


def test_render_escapes_untrusted_html() -> None:
    builder = _load_builder()
    html = builder.render_markdown("<script>alert(1)</script>", set())
    assert "<script>" not in html
    assert "&lt;script&gt;" in html


def test_markdown_links_rewrite_to_built_pages() -> None:
    builder = _load_builder()
    html = builder.render_markdown("[Limitations](../docs/LIMITATIONS.md)", {"limitations"})
    assert 'href="limitations.html"' in html
    html = builder.render_markdown("[Matrix](competitor_matrix.md)", {"competitor-matrix"})
    assert 'href="competitor-matrix.html"' in html


def test_build_writes_index_and_download(tmp_path: Path) -> None:
    builder = _load_builder()
    written = builder.build(tmp_path)
    names = {path.name for path in written}
    assert "index.html" in names
    assert "download.html" in names
    assert "limitations.html" in names
    assert (tmp_path / "assets" / "style.css").is_file()
    download = (tmp_path / "download.html").read_text(encoding="utf-8")
    assert "SHA-256" in download
    index = (tmp_path / "index.html").read_text(encoding="utf-8")
    assert "Never stall at a free limit" in index
    assert (tmp_path / "assets" / "part11_ops_vs_best_single.svg").is_file()
    report = (tmp_path / "part11.html").read_text(encoding="utf-8")
    assert 'href="assets/part11_ops_vs_best_single.svg"' in report


def test_check_local_links_flags_missing_target(tmp_path: Path) -> None:
    builder = _load_builder()
    (tmp_path / "index.html").write_text('<a href="missing.html">x</a>', encoding="utf-8")
    assert builder.check_local_links(tmp_path) == ["index.html: missing.html"]
