from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

import ops
from ops.paths import resource_path

if TYPE_CHECKING:
    from ops.config import AppConfig

APP_TARGET_BYTES = 200 * 1024 * 1024
TRACE_MAX_BYTES = 5 * 1024 * 1024
TRACE_BACKUPS = 3


@dataclass(frozen=True)
class ComponentSize:
    name: str
    bytes: int
    paths: list[str]

    def as_dict(self) -> dict[str, object]:
        return {
            "name": self.name,
            "bytes": self.bytes,
            "human": human_bytes(self.bytes),
            "paths": self.paths,
        }


def human_bytes(value: int) -> str:
    """Format a byte count for human-readable reports."""
    size = float(max(0, value))
    for unit in ("B", "KiB", "MiB", "GiB", "TiB"):
        if size < 1024.0 or unit == "TiB":
            return f"{size:.1f} {unit}" if unit != "B" else f"{int(size)} B"
        size /= 1024.0
    return f"{int(value)} B"


def path_size(path: str | Path) -> int:
    """Return the total size of a file or directory tree in bytes."""
    target = Path(path)
    try:
        if target.is_file():
            return target.stat().st_size
        if not target.is_dir():
            return 0
    except OSError:
        return 0
    total = 0
    for child in target.rglob("*"):
        try:
            if child.is_file():
                total += child.stat().st_size
        except OSError:
            continue
    return total


def trace_paths(config: AppConfig) -> list[Path]:
    """Return the JSONL/log paths Ops treats as disposable traces."""
    log_file = Path(config.service.log_file)
    bases = [
        Path(config.storage.explain_log),
        Path(config.storage.verification_log),
        Path(config.storage.collector_log),
        Path(config.storage.forecast_history),
        log_file,
    ]
    paths = list(bases)
    for base in bases:
        paths.extend(sorted(base.parent.glob(f"{base.name}.*")))
    return paths


def components(config: AppConfig) -> list[ComponentSize]:
    """Size the app, databases, traces, indexes, and local models."""
    app_paths = [
        Path(ops.__file__).resolve().parent,
        resource_path("web"),
        resource_path("data_hub"),
    ]
    groups: dict[str, list[Path]] = {
        "app": app_paths,
        "database": [
            Path(config.storage.sqlite),
            Path(config.storage.data_hub),
            Path(config.storage.auth),
        ],
        "traces": [
            *trace_paths(config),
            Path(config.storage.checkpoints),
            Path(config.storage.uploads),
            Path(config.storage.memory),
        ],
        "indexes": [Path(config.storage.index)],
        "models": [Path(config.storage.secret_store).parent / "models"],
    }
    return [
        ComponentSize(
            name=name,
            bytes=sum(path_size(path) for path in paths),
            paths=[str(path) for path in paths],
        )
        for name, paths in groups.items()
    ]


def audit(config: AppConfig) -> dict[str, object]:
    """Build a per-component disk report with an app size target check."""
    sized = components(config)
    app_bytes = next((item.bytes for item in sized if item.name == "app"), 0)
    return {
        "components": {item.name: item.as_dict() for item in sized},
        "total_bytes": sum(item.bytes for item in sized),
        "total_human": human_bytes(sum(item.bytes for item in sized)),
        "app_bytes": app_bytes,
        "app_human": human_bytes(app_bytes),
        "app_target_bytes": APP_TARGET_BYTES,
        "app_target_human": human_bytes(APP_TARGET_BYTES),
        "app_within_target": app_bytes <= APP_TARGET_BYTES,
    }


def rotate_if_needed(
    path: str | Path,
    *,
    max_bytes: int = TRACE_MAX_BYTES,
    backups: int = TRACE_BACKUPS,
) -> Path | None:
    """Rotate a JSONL/log file once it grows past the configured cap."""
    target = Path(path)
    if max_bytes <= 0 or backups < 0:
        return None
    try:
        if not target.is_file() or target.stat().st_size < max_bytes:
            return None
    except OSError:
        return None
    if backups == 0:
        target.unlink(missing_ok=True)
        return None
    target.parent.mkdir(parents=True, exist_ok=True)
    oldest = target.with_name(f"{target.name}.{backups}")
    oldest.unlink(missing_ok=True)
    for index in range(backups - 1, 0, -1):
        source = target.with_name(f"{target.name}.{index}")
        if source.exists():
            os.replace(source, target.with_name(f"{target.name}.{index + 1}"))
    rotated = target.with_name(f"{target.name}.1")
    os.replace(target, rotated)
    return rotated
