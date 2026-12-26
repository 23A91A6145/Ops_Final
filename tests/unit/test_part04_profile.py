from __future__ import annotations

import json
from pathlib import Path

from ops.project.profile import detect_project, init_project, load_profile


def _write_python_project(root: Path) -> None:
    (root / "pyproject.toml").write_text(
        "[project]\n"
        'name = "demo-lib"\n'
        'requires-python = ">=3.12"\n'
        "\n"
        "[tool.ruff]\n"
        "line-length = 100\n",
        encoding="utf-8",
    )
    (root / "README.md").write_text("# demo-lib\n\nA tiny Python library.\n", encoding="utf-8")
    (root / "demo.py").write_text("def add(a, b):\n    return a + b\n", encoding="utf-8")


def test_init_python_project_writes_profile(tmp_path: Path) -> None:
    _write_python_project(tmp_path)
    profile = init_project(tmp_path, name="demo-lib", write=True)
    assert profile.name == "demo-lib"
    assert "python" in profile.languages
    assert profile.commands["test"] == "python -m pytest -q"
    assert profile.commands["lint"] == "ruff check ."
    assert profile.command_status["test"] == "inferred"
    assert profile.privacy.private is True
    assert ".env" in profile.privacy.local_only
    loaded = load_profile(tmp_path)
    assert loaded.name == "demo-lib"


def test_detect_js_project_reads_scripts_without_execution(tmp_path: Path) -> None:
    (tmp_path / "package.json").write_text(
        json.dumps(
            {
                "name": "web-demo",
                "scripts": {"test": "node --test", "lint": "eslint .", "build": "vite build"},
                "devDependencies": {"typescript": "^5.0.0"},
            }
        ),
        encoding="utf-8",
    )
    profile = detect_project(tmp_path)
    assert "javascript" in profile.languages
    assert "typescript" in profile.languages
    assert profile.commands["test"] == "node --test"
    assert profile.commands["build"] == "vite build"
    assert all(status == "inferred" for status in profile.command_status.values())


def test_detect_go_and_rust_projects(tmp_path: Path) -> None:
    go_dir = tmp_path / "go"
    go_dir.mkdir()
    (go_dir / "go.mod").write_text("module example.com/demo\n\ngo 1.22\n", encoding="utf-8")
    rust_dir = tmp_path / "rust"
    rust_dir.mkdir()
    (rust_dir / "Cargo.toml").write_text(
        '[package]\nname = "demo"\nversion = "0.1.0"\n',
        encoding="utf-8",
    )
    go_profile = detect_project(go_dir)
    rust_profile = detect_project(rust_dir)
    assert "go" in go_profile.languages
    assert go_profile.commands["test"] == "go test ./..."
    assert "rust" in rust_profile.languages
    assert rust_profile.commands["lint"] == "cargo clippy --all-targets --all-features"


def test_private_paths_are_excluded_by_profile(tmp_path: Path) -> None:
    profile = init_project(tmp_path, write=False)
    assert profile.is_private_path(tmp_path / "secrets" / "key.txt")
    assert profile.is_private_path(tmp_path / ".env")
    assert not profile.is_private_path(tmp_path / "README.md")


def test_detect_unknown_project_does_not_invent_a_test_command(tmp_path: Path) -> None:
    (tmp_path / "README.md").write_text("# notes\n", encoding="utf-8")
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "app.py").write_text("print('hi')\n", encoding="utf-8")
    profile = detect_project(tmp_path)
    assert profile.languages == ["unknown"]
    assert "test" not in profile.commands
