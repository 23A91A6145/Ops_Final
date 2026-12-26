"""Variable resolution with secret masking and keyring storage."""

from __future__ import annotations

import os
import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel

from ops.config import AppConfig
from ops.project.profile import ProjectProfile, ProjectVariableSpec, load_profile
from ops.secrets.store import SecretStore

NAME_RE = re.compile(r"^[A-Z][A-Z0-9_]*$")
SECRET_NAME_RE = re.compile(r"(TOKEN|SECRET|PASSWORD|PASSPHRASE|API_KEY|PRIVATE_KEY)")
MAX_ENV_BYTES = 1024 * 1024
MAX_ENV_LINES = 5000


class StrictModel(BaseModel):
    model_config = {"extra": "forbid"}


@dataclass(frozen=True)
class ResolvedVariable:
    name: str
    value: str | None
    source: str
    secret: bool = False

    @property
    def present(self) -> bool:
        return self.value is not None

    def as_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "source": self.source,
            "present": self.present,
            "secret": self.secret,
        }


@dataclass(frozen=True)
class VariableStatus:
    name: str
    source: str
    secret: bool
    present: bool
    value: str | None = None

    @property
    def masked(self) -> bool:
        return self.secret

    def as_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "status": "SET" if self.present else "MISSING",
            "source": self.source,
            "secret": self.secret,
        }


@dataclass(frozen=True)
class EnvImportReport:
    names: list[str] = field(default_factory=list)
    applied: int = 0
    dry_run: bool = True

    def as_dict(self) -> dict[str, Any]:
        return {"names": self.names, "applied": self.applied, "dry_run": self.dry_run}


def validate_name(name: str) -> str:
    if not NAME_RE.match(name):
        raise ValueError(f"variable name {name!r} must match ^[A-Z][A-Z0-9_]*$")
    return name


def parse_env_file(path: str | Path) -> dict[str, str]:
    env_path = Path(path)
    if env_path.stat().st_size > MAX_ENV_BYTES:
        raise ValueError("env file exceeds 1 MiB")
    values: dict[str, str] = {}
    with env_path.open("r", encoding="utf-8", errors="strict") as handle:
        for number, raw_line in enumerate(handle, start=1):
            if number > MAX_ENV_LINES:
                raise ValueError("env file exceeds 5000 lines")
            line = raw_line.strip()
            if not line or line.startswith("#"):
                continue
            if line.startswith("export "):
                line = line[len("export ") :].lstrip()
            if "=" not in line:
                raise ValueError(f"invalid env line {number}: expected KEY=VALUE")
            key, value = line.split("=", 1)
            validate_name(key.strip())
            value = value.strip()
            if len(value) >= 2 and value[0] == value[-1] and value[0] in {"'", '"'}:
                value = value[1:-1]
            if "$(" in value or "`" in value or "\x00" in value:
                raise ValueError(f"invalid env line {number}: shell syntax is not supported")
            values[key.strip()] = value
    return values


class VariableManager:
    def __init__(
        self,
        config: AppConfig,
        *,
        project_root: str | Path | None = None,
        env: Mapping[str, str] | None = None,
        cli: Mapping[str, str] | None = None,
        secrets: SecretStore | None = None,
        profile: ProjectProfile | None = None,
    ) -> None:
        self.config = config
        self.project_root = Path(project_root).resolve() if project_root else Path.cwd().resolve()
        self.env = os.environ if env is None else dict(env)
        self.cli = dict(cli or {})
        self.secrets = secrets or SecretStore(config.storage.secret_store)
        profile_path = self.project_root / "ops.project.yaml"
        self.profile = profile or (
            load_profile(self.project_root) if profile_path.exists() else None
        )
        self.definitions = (
            dict(self.profile.variables)
            if self.profile
            else {
                key: ProjectVariableSpec(kind=value)
                for key, value in {
                    "TEST_CMD": "string",
                    "LINT_CMD": "string",
                    "DEADLINE": "string",
                    "PRIVACY": "string",
                    "DEFAULT_MODE": "string",
                }.items()
            }
        )
        self.values_path = Path(config.storage.variables)
        self.global_values = self._load_global_values()

    def _load_global_values(self) -> dict[str, str]:
        if not self.values_path.exists():
            return {}
        try:
            data: Any = yaml.safe_load(self.values_path.read_text(encoding="utf-8")) or {}
        except (OSError, yaml.YAMLError):
            return {}
        if not isinstance(data, dict):
            return {}
        return {str(key): str(value) for key, value in data.items()}

    def _write_global_values(self) -> None:
        self.values_path.parent.mkdir(parents=True, exist_ok=True)
        self.values_path.write_text(
            yaml.safe_dump(self.global_values, sort_keys=True), encoding="utf-8"
        )
        self.values_path.chmod(0o600)

    def _spec(self, name: str) -> ProjectVariableSpec:
        validate_name(name)
        spec = self.definitions.get(name)
        if spec is not None:
            return spec
        secret = bool(SECRET_NAME_RE.search(name))
        return ProjectVariableSpec(kind="secret" if secret else "string", secret=secret)

    def _secret_value(self, name: str) -> str | None:
        try:
            return self.secrets.get(f"var:{name}")
        except Exception:
            return None

    def resolve(self, name: str) -> ResolvedVariable:
        spec = self._spec(name)
        if name in self.cli:
            return ResolvedVariable(name, self.cli[name], "cli", spec.secret)
        if spec.secret:
            value = self._secret_value(name)
            return ResolvedVariable(name, value, "secret_store" if value else "missing", True)
        if name in self.env:
            return ResolvedVariable(name, self.env[name], "env")
        if spec.value is not None:
            return ResolvedVariable(name, spec.value, "project_yaml")
        if name in self.global_values:
            return ResolvedVariable(name, self.global_values[name], "global_config")
        return ResolvedVariable(name, None, "missing")

    def set(self, name: str, value: str, *, secret: bool | None = None) -> None:
        spec = self._spec(name)
        is_secret = spec.secret if secret is None else secret
        if is_secret:
            self.secrets.set(f"var:{name}", value)
            if name in self.global_values:
                del self.global_values[name]
                self._write_global_values()
            return
        self.global_values[name] = value
        self._write_global_values()

    def unset(self, name: str) -> bool:
        validate_name(name)
        removed = self.secrets.delete(f"var:{name}")
        if name in self.global_values:
            del self.global_values[name]
            self._write_global_values()
            removed = True
        return removed

    def list(self) -> list[VariableStatus]:
        names = set(self.definitions) | set(self.global_values) | set(self.cli)
        names.update(name for name in self.env if NAME_RE.match(name))
        names.update(provider.removeprefix("var:") for provider in self.secrets.list_providers())
        statuses: list[VariableStatus] = []
        for name in sorted(names):
            resolved = self.resolve(name)
            statuses.append(
                VariableStatus(
                    name=name,
                    source=resolved.source,
                    secret=resolved.secret or bool(SECRET_NAME_RE.search(name)),
                    present=resolved.present,
                )
            )
        return statuses

    def import_env(self, path: str | Path, *, confirm: bool = False) -> EnvImportReport:
        parsed = parse_env_file(path)
        names = sorted(parsed)
        for name in names:
            validate_name(name)
        if not confirm:
            return EnvImportReport(names=names, applied=0, dry_run=True)
        for name in names:
            self.set(name, parsed[name])
        return EnvImportReport(names=names, applied=len(names), dry_run=False)
