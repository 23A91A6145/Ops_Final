from __future__ import annotations

from pathlib import Path

from ops.config import AppConfig
from ops.index.retrieve import IndexStore
from ops.index.symbols import extract_symbols


def _make_project(root: Path) -> list[Path]:
    src = root / "src"
    src.mkdir(parents=True, exist_ok=True)
    app = src / "app.py"
    app.write_text(
        "from __future__ import annotations\n"
        "\n"
        "MAX_RETRIES = 3\n"
        "\n"
        "\n"
        "class Client:\n"
        "    def retry(self) -> str:\n"
        '        return "retrying"\n'
        "\n"
        "\n"
        "def connect() -> None:\n"
        "    pass\n",
        encoding="utf-8",
    )
    readme = root / "README.md"
    readme.write_text("# Demo\n\nUse retry logic when connect fails.\n", encoding="utf-8")
    secret = root / ".env"
    secret.write_text("API_KEY=do-not-index\n", encoding="utf-8")
    return [app, readme, secret]


def test_index_searches_symbols_and_docs_and_skips_private_files(
    config: AppConfig, tmp_path: Path
) -> None:
    paths = _make_project(tmp_path)
    store = IndexStore(config.storage.index, config.index)
    report = store.index(tmp_path, paths, exclude_globs=config.index.exclude_globs)
    assert report.files_indexed >= 2
    assert report.files_skipped >= 1
    results = store.search("retry", top_k=5)
    assert results
    assert any(result.path == "README.md" or "Client" in result.title for result in results)
    assert all(".env" not in result.path for result in results)
    assert store.stats()["chunks"] > 0


def test_incremental_index_removes_stale_chunks(config: AppConfig, tmp_path: Path) -> None:
    paths = _make_project(tmp_path)
    store = IndexStore(config.storage.index, config.index)
    store.index(tmp_path, paths, exclude_globs=config.index.exclude_globs)
    app = paths[0]
    app.write_text("def renamed() -> None:\n    pass\n", encoding="utf-8")
    store.index(tmp_path, paths, exclude_globs=config.index.exclude_globs)
    assert store.search("MAX_RETRIES") == []
    assert store.search("renamed")


def test_search_matches_any_query_token(config: AppConfig, tmp_path: Path) -> None:
    paths = _make_project(tmp_path)
    store = IndexStore(config.storage.index, config.index)
    store.index(tmp_path, paths, exclude_globs=config.index.exclude_globs)
    assert store.search("retry behavior connect", top_k=5)


def test_fts_query_syntax_is_escaped(config: AppConfig, tmp_path: Path) -> None:
    _make_project(tmp_path)
    store = IndexStore(config.storage.index, config.index)
    store.index(tmp_path, list(tmp_path.rglob("*")), exclude_globs=config.index.exclude_globs)
    assert store.search('retry" OR *') is not None
    assert store.search("AND OR NOT") is not None


def test_python_ast_symbol_extraction_never_executes_code(tmp_path: Path) -> None:
    path = tmp_path / "unsafe.py"
    path.write_text(
        "import os\nos.environ['PWNED'] = '1'\n\ndef safe():\n    return 42\n",
        encoding="utf-8",
    )
    symbols = extract_symbols(path)
    assert any(symbol.name == "safe" for symbol in symbols)
    import os

    assert "PWNED" not in os.environ
