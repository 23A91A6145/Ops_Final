"""Project profile detection and persistence."""

from __future__ import annotations

import fnmatch
import json
import re
import tomllib
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, ConfigDict, Field, field_validator

DEFAULT_PRIVATE_PATHS = [
    ".ops/**",
    ".git/**",
    "**/.git/**",
    ".env",
    ".env.*",
    "**/.env",
    "**/.env.*",
    "secrets/**",
    "**/secrets/**",
    "keys/**",
    "**/keys/**",
    "*.enc",
    "*.pem",
    "*.key",
]

DEFAULT_EXCLUDE_GLOBS = [
    *DEFAULT_PRIVATE_PATHS,
    "node_modules/**",
    "**/node_modules/**",
    ".venv/**",
    "**/.venv/**",
]

DEFAULT_VARIABLES = {
    "TEST_CMD": "string",
    "LINT_CMD": "string",
    "DEADLINE": "string",
    "PRIVACY": "string",
    "DEFAULT_MODE": "string",
}

MAX_MANIFEST_BYTES = 2 * 1024 * 1024


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ProjectVariableSpec(StrictModel):
    kind: str = "string"
    value: str | None = None
    secret: bool = False
    required: bool = False
    description: str | None = None

    @field_validator("kind")
    @classmethod
    def valid_kind(cls, value: str) -> str:
        if value not in {"string", "int", "bool", "path", "secret"}:
            raise ValueError("variable kind must be string, int, bool, path, or secret")
        return value


class ProjectPrivacy(StrictModel):
    private: bool = True
    local_only: list[str] = Field(default_factory=lambda: list(DEFAULT_PRIVATE_PATHS))


class ProjectIndex(StrictModel):
    exclude_globs: list[str] = Field(default_factory=lambda: list(DEFAULT_EXCLUDE_GLOBS))


class ProjectProfile(StrictModel):
    name: str
    root: str = ""
    languages: list[str] = Field(default_factory=list)
    frameworks: list[str] = Field(default_factory=list)
    ignore_files: list[str] = Field(default_factory=list)
    commands: dict[str, str] = Field(default_factory=dict)
    command_status: dict[str, str] = Field(default_factory=dict)
    privacy: ProjectPrivacy = Field(default_factory=ProjectPrivacy)
    preferences: list[str] = Field(default_factory=list)
    variables: dict[str, ProjectVariableSpec] = Field(default_factory=dict)
    deadline: str | None = None
    index: ProjectIndex = Field(default_factory=ProjectIndex)

    def is_private_path(self, path: str | Path) -> bool:
        candidate = Path(path)
        if candidate.is_absolute():
            try:
                relative = candidate.resolve().relative_to(Path(self.root).resolve())
            except (ValueError, OSError):
                return True
        else:
            relative = candidate
        posix = relative.as_posix()
        if posix.startswith("./"):
            posix = posix[2:]
        return any(fnmatch.fnmatch(posix, pattern) for pattern in self.privacy.local_only)

    def as_dict(self) -> dict[str, Any]:
        data = self.model_dump(exclude={"root"}, exclude_none=True)
        return data


def _read_bounded(path: Path) -> str | None:
    if not path.is_file() or path.stat().st_size > MAX_MANIFEST_BYTES:
        return None
    return path.read_text(encoding="utf-8", errors="replace")


def _parse_json(text: str) -> dict[str, Any]:
    def reject_constant(_: str) -> None:
        raise ValueError("non-finite JSON number")

    value = json.loads(text, parse_constant=reject_constant)
    if not isinstance(value, dict):
        raise ValueError("manifest root must be an object")
    return value


def _dependencies(raw: dict[str, Any]) -> set[str]:
    names: set[str] = set()
    for key in ("dependencies", "devDependencies", "optionalDependencies"):
        value = raw.get(key)
        if isinstance(value, dict):
            names.update(str(name).lower() for name in value)
    return names


FRAMEWORK_PACKAGES = {
    "fastapi": "fastapi",
    "django": "django",
    "flask": "flask",
    "pytest": "pytest",
    "react": "react",
    "next": "nextjs",
    "vue": "vue",
    "svelte": "svelte",
    "express": "express",
    "vite": "vite",
    "@angular/core": "angular",
    "@nestjs/core": "nestjs",
    "gin-gonic/gin": "gin",
    "labstack/echo": "echo",
    "gofiber/fiber": "fiber",
    "actix-web": "actix",
    "axum": "axum",
    "rocket": "rocket",
}

IGNORE_FILES = (".gitignore", ".opsignore")


def _dependency_name(raw: str) -> str:
    text = raw.strip().strip("\"'")
    if not text or text.startswith(("#", "-", "git+", "http://", "https://")):
        return ""
    if text.startswith("@"):
        name = re.split(r"[\s\[<>=!~;]", text, maxsplit=1)[0].strip().lower()
    else:
        name = re.split(r"[\s\[<>=!~;@]", text, maxsplit=1)[0].strip().lower()
    return name


def _dependency_list(value: object) -> list[str]:
    if isinstance(value, list):
        return [str(item) for item in value if isinstance(item, str)]
    if isinstance(value, dict):
        return [str(key) for key in value]
    return []


def _framework_names(dependencies: set[str]) -> set[str]:
    found: set[str] = set()
    for dependency in dependencies:
        normalized = dependency.lower().replace("_", "-")
        for package, framework in FRAMEWORK_PACKAGES.items():
            if normalized == package or normalized.startswith(package + "-"):
                found.add(framework)
    return found


def _mentioned_frameworks(text: str) -> set[str]:
    lowered = text.lower()
    found: set[str] = set()
    for package, framework in FRAMEWORK_PACKAGES.items():
        if package in {"@angular/core", "@nestjs/core"}:
            continue
        if re.search(rf"(?<![a-z0-9_-]){re.escape(package)}(?![a-z0-9_-])", lowered):
            found.add(framework)
    return found


def detect_project(root: str | Path) -> ProjectProfile:
    project_root = Path(root).resolve()
    name = project_root.name
    languages: list[str] = []
    frameworks: set[str] = set()
    dependencies: set[str] = set()
    commands: dict[str, str] = {}
    pyproject = _read_bounded(project_root / "pyproject.toml")
    if pyproject is not None:
        data = tomllib.loads(pyproject)
        project = data.get("project", {})
        if isinstance(project, dict) and project.get("name"):
            name = str(project["name"])
        if isinstance(project, dict):
            dependencies.update(
                _dependency_name(item) for item in _dependency_list(project.get("dependencies"))
            )
            optional = project.get("optional-dependencies")
            if isinstance(optional, dict):
                for items in optional.values():
                    dependencies.update(_dependency_name(item) for item in _dependency_list(items))
        groups = data.get("dependency-groups")
        if isinstance(groups, dict):
            for items in groups.values():
                dependencies.update(_dependency_name(item) for item in _dependency_list(items))
        tool = data.get("tool")
        poetry = tool.get("poetry", {}) if isinstance(tool, dict) else {}
        if isinstance(poetry, dict):
            dependencies.update(
                _dependency_name(item) for item in _dependency_list(poetry.get("dependencies"))
            )
        languages.append("python")
        tool = data.get("tool", {})
        if "pytest" in tool or "pytest" in str(data.get("dependency-groups", "")):
            commands["test"] = "python -m pytest -q"
            frameworks.add("pytest")
        if "ruff" in tool:
            commands["lint"] = "ruff check ."
        if data.get("build-system"):
            commands["build"] = "python -m build"
    requirements = _read_bounded(project_root / "requirements.txt")
    if requirements is not None:
        if "python" not in languages:
            languages.append("python")
        dependencies.update(
            _dependency_name(line)
            for line in requirements.splitlines()
            if line.strip() and not line.strip().startswith("#")
        )
    package = _read_bounded(project_root / "package.json")
    if package is not None:
        data = _parse_json(package)
        if data.get("name"):
            name = str(data["name"])
        dependencies.update(_dependencies(data))
        if "typescript" in dependencies:
            languages.append("typescript")
        if "javascript" not in languages:
            languages.append("javascript")
        scripts = data.get("scripts", {})
        if isinstance(scripts, dict):
            for key in ("test", "lint", "build"):
                value = scripts.get(key)
                if isinstance(value, str) and value:
                    commands[key] = value
    go_mod = _read_bounded(project_root / "go.mod")
    if go_mod is not None:
        languages.append("go")
        frameworks.update(_mentioned_frameworks(go_mod))
        commands.setdefault("test", "go test ./...")
        commands.setdefault("build", "go build ./...")
    cargo = _read_bounded(project_root / "Cargo.toml")
    if cargo is not None:
        languages.append("rust")
        frameworks.update(_mentioned_frameworks(cargo))
        commands.setdefault("test", "cargo test")
        commands.setdefault("lint", "cargo clippy --all-targets --all-features")
        commands.setdefault("build", "cargo build")
    frameworks.update(_framework_names(dependencies))
    if not languages:
        languages = ["unknown"]
    if "python" in languages:
        commands.setdefault("test", "python -m pytest -q")
    ignore_files = [name for name in IGNORE_FILES if (project_root / name).is_file()]
    variables = {key: ProjectVariableSpec(kind=value) for key, value in DEFAULT_VARIABLES.items()}
    return ProjectProfile(
        name=name,
        root=str(project_root),
        languages=sorted(set(languages)),
        frameworks=sorted(frameworks),
        ignore_files=ignore_files,
        commands=commands,
        command_status={key: "inferred" for key in commands},
        variables=variables,
    )


def init_project(
    root: str | Path,
    *,
    name: str | None = None,
    variables: dict[str, ProjectVariableSpec] | None = None,
    write: bool = True,
) -> ProjectProfile:
    profile = detect_project(root)
    if name:
        profile.name = name
    if variables is not None:
        profile.variables = {
            key: (
                value
                if isinstance(value, ProjectVariableSpec)
                else ProjectVariableSpec(kind=str(value))
            )
            for key, value in variables.items()
        }
    if write:
        save_profile(root, profile)
    return profile


def save_profile(root: str | Path, profile: ProjectProfile) -> Path:
    project_root = Path(root).resolve()
    path = project_root / "ops.project.yaml"
    path.write_text(yaml.safe_dump(profile.as_dict(), sort_keys=True), encoding="utf-8")
    path.chmod(0o600)
    return path


def load_profile(root: str | Path) -> ProjectProfile:
    project_root = Path(root).resolve()
    path = project_root / "ops.project.yaml"
    raw = _read_bounded(path)
    if raw is None:
        raise FileNotFoundError(f"project profile not found: {path}")
    try:
        data = yaml.safe_load(raw) or {}
    except yaml.YAMLError as exc:
        raise ValueError(f"invalid project profile: {path}") from exc
    if not isinstance(data, dict):
        raise ValueError(f"project profile root must be a mapping: {path}")
    data["root"] = str(project_root)
    return ProjectProfile.model_validate(data)
