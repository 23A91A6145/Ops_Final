from __future__ import annotations

import json
import os
import platform
import re
import sys
import zipfile
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from ops import __version__
from ops.config import AppConfig

_SECRET_KEY = re.compile(
    r"(^|_)(api[_-]?key|apikey|token|secret|password|passwd|authorization|cookie)(_|$)",
    re.IGNORECASE,
)
_SAFE_SUFFIXES = ("_env", "_file", "_url", "_path", "_name")
_SECRET_PATTERNS = [
    re.compile(r"(?i)(bearer\s+)[A-Za-z0-9._~+/=-]+"),
    re.compile(
        r"(?i)((?:api[_-]?key|token|secret|password|authorization)\s*[:=]\s*)['\"]?[^\s,'\"}]+"
    ),
    re.compile(r"\bsk-[A-Za-z0-9_-]{8,}\b"),
    re.compile(r"\bhf_[A-Za-z0-9]{8,}\b"),
    re.compile(r"\bgsk_[A-Za-z0-9]{8,}\b"),
    re.compile(r"\bAIza[A-Za-z0-9_-]{20,}\b"),
    re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{8,}\b"),
]
_REDACTED = "[REDACTED]"


@dataclass(frozen=True)
class BundlePreview:
    files: dict[str, str]

    def as_dict(self) -> dict[str, Any]:
        return {
            "files": [
                {"name": name, "preview": preview} for name, preview in sorted(self.files.items())
            ]
        }


def redact_text(value: str) -> str:
    cleaned = value
    for pattern in _SECRET_PATTERNS:
        if pattern.groups:
            cleaned = pattern.sub(lambda match: f"{match.group(1)}{_REDACTED}", cleaned)
        else:
            cleaned = pattern.sub(_REDACTED, cleaned)
    return cleaned


def redact(value: Any, *, key: str = "") -> Any:
    if isinstance(value, dict):
        result: dict[str, Any] = {}
        for item_key, item_value in value.items():
            key_text = str(item_key)
            if (
                _SECRET_KEY.search(key_text)
                and not key_text.lower().endswith(_SAFE_SUFFIXES)
                and key_text not in {"keys", "api_key_env"}
            ):
                result[key_text] = _REDACTED
            else:
                result[key_text] = redact(item_value, key=key_text)
        return result
    if isinstance(value, list):
        return [redact(item) for item in value]
    if isinstance(value, str):
        return redact_text(value)
    return value


def collect_files(
    config: AppConfig,
    *,
    doctor_report: dict[str, Any],
    service_status: dict[str, Any],
    max_log_bytes: int = 200_000,
    max_decisions: int = 20,
) -> dict[str, str]:
    files: dict[str, str] = {
        "README.txt": (
            "Ops diagnostics bundle. Secrets are redacted before writing. "
            "Inspect this archive before sharing it.\n"
        ),
        "versions.txt": _versions_text(),
        "doctor.json": json.dumps(redact(doctor_report), indent=2, sort_keys=True) + "\n",
        "service.json": json.dumps(redact(service_status), indent=2, sort_keys=True) + "\n",
        "config.redacted.json": (
            json.dumps(redact(config.model_dump(mode="json")), indent=2, sort_keys=True) + "\n"
        ),
    }
    log_paths = {
        "gateway.log": Path(config.service.log_file),
        "collector.log": Path(config.storage.collector_log),
    }
    for name, path in log_paths.items():
        if not path.exists() or not path.is_file():
            continue
        try:
            raw = path.read_bytes()[-max_log_bytes:]
        except OSError:
            continue
        text = raw.decode("utf-8", errors="replace")
        files[f"logs/{name}"] = redact_text(text)
    decisions = Path(config.storage.explain_log)
    if decisions.exists() and decisions.is_file():
        entries: list[Any] = []
        try:
            lines = decisions.read_text(encoding="utf-8", errors="replace").splitlines()
            for line in lines[-max_decisions:]:
                try:
                    parsed: Any = json.loads(line)
                except ValueError:
                    continue
                if isinstance(parsed, dict):
                    entries.append(_safe_decision(parsed))
        except OSError:
            entries = []
        files["decisions.json"] = json.dumps(entries, indent=2, sort_keys=True) + "\n"
    return files


def preview(files: dict[str, str], *, chars: int = 600) -> BundlePreview:
    return BundlePreview(
        files={
            name: redact_text(content[:chars]) + ("..." if len(content) > chars else "")
            for name, content in files.items()
        }
    )


def write_bundle(output: str | Path, files: dict[str, str]) -> Path:
    target = Path(output)
    target.parent.mkdir(parents=True, exist_ok=True)
    manifest = {
        "created_at": datetime.now(UTC).isoformat(),
        "version": __version__,
        "files": sorted(files),
        "redacted": True,
    }
    temporary = target.with_name(f".{target.name}.tmp")
    with zipfile.ZipFile(temporary, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("manifest.json", json.dumps(manifest, indent=2, sort_keys=True) + "\n")
        for name, content in sorted(files.items()):
            archive.writestr(name, content)
    temporary.chmod(0o600)
    os.replace(temporary, target)
    return target


def _safe_decision(entry: dict[str, Any]) -> dict[str, Any]:
    selected = entry.get("selected")
    selected_model = selected.get("model") if isinstance(selected, dict) else None
    classification = entry.get("classification")
    task_type = classification.get("task_type") if isinstance(classification, dict) else None
    return {
        "timestamp": entry.get("timestamp"),
        "request_id": entry.get("request_id"),
        "session_id": entry.get("session_id"),
        "requested_model": entry.get("requested_model"),
        "selected_model": selected_model,
        "task_type": task_type,
        "reason": redact_text(str(entry.get("reason") or "")),
        "step_index": entry.get("step_index"),
        "tokens": entry.get("tokens"),
    }


def _versions_text() -> str:
    lines = [
        f"ops={__version__}",
        f"python={sys.version.split()[0]}",
        f"platform={platform.platform()}",
        f"machine={platform.machine()}",
        f"uname={platform.system()} {platform.release()}",
    ]
    return "\n".join(lines) + "\n"
