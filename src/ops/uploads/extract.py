"""Safe upload intake and archive extraction."""

from __future__ import annotations

import hashlib
import io
import json
import re
import shutil
import stat
import tarfile
import uuid
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ops.config import AppConfig, UploadsConfig

SAFE_COMPONENT_RE = re.compile(r"^[A-Za-z0-9._ -]+$")
SESSION_RE = re.compile(r"^[A-Za-z0-9_-]+$")
ARCHIVE_EXTENSIONS = {".zip", ".tar", ".gz", ".tgz"}
TEXT_EXTENSIONS = {
    ".txt",
    ".md",
    ".markdown",
    ".csv",
    ".json",
    ".yaml",
    ".yml",
    ".toml",
    ".py",
    ".js",
    ".jsx",
    ".ts",
    ".tsx",
    ".go",
    ".rs",
    ".java",
    ".c",
    ".cpp",
    ".h",
    ".sql",
    ".sh",
    ".log",
}


@dataclass(frozen=True)
class UploadItem:
    name: str
    data: bytes
    media_type: str | None = None


@dataclass(frozen=True)
class ManifestFile:
    name: str
    stored_name: str
    kind: str
    size_bytes: int
    sha256: str
    source: str = "upload"
    status: str = "extracted"

    def as_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "stored_name": self.stored_name,
            "kind": self.kind,
            "size_bytes": self.size_bytes,
            "sha256": self.sha256,
            "source": self.source,
            "status": self.status,
        }


@dataclass(frozen=True)
class SkipRecord:
    name: str
    reason: str
    sha256: str | None = None

    def as_dict(self) -> dict[str, Any]:
        return {"name": self.name, "reason": self.reason, "sha256": self.sha256}


@dataclass(frozen=True)
class UploadManifest:
    session_id: str
    files: list[ManifestFile] = field(default_factory=list)
    skipped: list[SkipRecord] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return {
            "session_id": self.session_id,
            "files": [item.as_dict() for item in self.files],
            "skipped": [item.as_dict() for item in self.skipped],
        }


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _safe_component(component: str) -> bool:
    return bool(SAFE_COMPONENT_RE.match(component)) and component not in {".", ".."}


def safe_upload_name(name: str) -> str:
    candidate = name.replace("\\", "/")
    if (
        not candidate
        or candidate.startswith("/")
        or ":" in candidate
        or ".." in candidate.split("/")
    ):
        raise ValueError("unsafe_upload_name")
    parts = candidate.split("/")
    if len(parts) != 1 or not _safe_component(parts[0]):
        raise ValueError("unsafe_upload_name")
    if len(parts[0]) > 255:
        raise ValueError("name_too_long")
    return parts[0]


def safe_member_path(name: str) -> str:
    candidate = name.replace("\\", "/")
    if not candidate or candidate.startswith("/") or ":" in candidate:
        raise ValueError("unsafe_path")
    parts = candidate.split("/")
    if any(part in {"", ".", ".."} for part in parts) or not all(
        _safe_component(part) for part in parts
    ):
        raise ValueError("unsafe_path")
    if len(candidate) > 1024:
        raise ValueError("path_too_long")
    return "/".join(parts)


def _extension(name: str) -> str:
    return Path(name).suffix.lower()


def _kind(name: str, data: bytes) -> str:
    extension = _extension(name)
    if extension in ARCHIVE_EXTENSIONS:
        return "archive"
    if extension == ".pdf" or data.startswith(b"%PDF-"):
        return "pdf"
    if extension == ".docx" or data[:2] == b"PK":
        return "docx"
    if extension in TEXT_EXTENSIONS:
        return "text"
    return "unknown"


class UploadManager:
    def __init__(self, config: AppConfig, *, root: str | Path | None = None) -> None:
        self.config = config
        self.limits: UploadsConfig = config.uploads
        self.root = Path(root or config.storage.uploads).resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        self.root.chmod(0o700)

    def _session_dir(self, session_id: str | None) -> Path:
        safe_id = session_id or f"session-{uuid.uuid4().hex}"
        if not SESSION_RE.match(safe_id):
            safe_id = f"session-{uuid.uuid4().hex}"
        path = self.root / safe_id
        path.mkdir(parents=True, exist_ok=True)
        path.chmod(0o700)
        return path

    def _write(self, session_dir: Path, name: str, data: bytes) -> str:
        safe_name = Path(name).name.replace(" ", "_")
        stored_name = f"{uuid.uuid4().hex}-{safe_name}"
        path = session_dir / stored_name
        with path.open("xb") as handle:
            handle.write(data)
        path.chmod(0o600)
        return stored_name

    def _record(
        self,
        session_dir: Path,
        name: str,
        data: bytes,
        kind: str,
        status: str = "extracted",
    ) -> ManifestFile:
        return ManifestFile(
            name=name,
            stored_name=self._write(session_dir, name, data),
            kind=kind,
            size_bytes=len(data),
            sha256=sha256_bytes(data),
            status=status,
        )

    def extract(
        self,
        items: list[UploadItem],
        *,
        session_id: str | None = None,
        workspace_id: str | None = None,
        user_id: str | None = None,
    ) -> UploadManifest:
        if session_id and not SESSION_RE.match(session_id):
            session_id = None
        if session_id and workspace_id is not None:
            existing_owner = self._owner(session_id)
            if existing_owner is not None and existing_owner.get("workspace_id") != workspace_id:
                raise ValueError("upload session not found")
        session_dir = self._session_dir(session_id)
        manifest = UploadManifest(session_id=session_dir.name)
        owner = None
        if workspace_id is not None:
            existing_owner = self._owner(session_dir.name)
            if existing_owner is None:
                owner = {"workspace_id": workspace_id, "user_id": user_id or ""}
            else:
                owner = existing_owner
        if len(items) > self.limits.max_files:
            manifest.skipped.append(SkipRecord("upload_batch", "file_count_limit"))
            self._save_manifest(manifest, owner=owner)
            return manifest
        for item in items:
            self._extract_item(item, session_dir, manifest, depth=0)
        self._save_manifest(manifest, owner=owner)
        return manifest

    def _extract_item(
        self,
        item: UploadItem,
        session_dir: Path,
        manifest: UploadManifest,
        *,
        depth: int,
    ) -> None:
        digest = sha256_bytes(item.data)
        try:
            name = safe_upload_name(item.name)
        except ValueError as exc:
            manifest.skipped.append(SkipRecord(item.name, str(exc), digest))
            return
        extension = _extension(name)
        if extension not in self.limits.allowed_extensions:
            manifest.skipped.append(SkipRecord(name, "extension_not_allowed", digest))
            return
        limit = (
            self.limits.max_archive_bytes
            if extension in ARCHIVE_EXTENSIONS
            else self.limits.max_file_bytes
        )
        if len(item.data) > limit:
            manifest.skipped.append(SkipRecord(name, "size_limit", digest))
            return
        kind = _kind(name, item.data)
        if kind == "archive":
            if depth >= self.limits.nested_archive_depth:
                manifest.skipped.append(SkipRecord(name, "nested_archive_limit", digest))
                return
            if extension in {".zip"} and not item.data.startswith((b"PK\x03\x04", b"PK\x05\x06")):
                manifest.skipped.append(SkipRecord(name, "magic_mismatch", digest))
                return
            if extension in {".pdf"} and not item.data.startswith(b"%PDF-"):
                manifest.skipped.append(SkipRecord(name, "magic_mismatch", digest))
                return
            if extension in TEXT_EXTENSIONS:
                try:
                    item.data.decode("utf-8")
                except UnicodeDecodeError:
                    manifest.skipped.append(SkipRecord(name, "magic_mismatch", digest))
                    return
            if extension == ".zip":
                self._extract_zip(item.data, name, session_dir, manifest)
            else:
                self._extract_tar(item.data, name, session_dir, manifest)
            return
        if kind == "unknown":
            manifest.skipped.append(SkipRecord(name, "unsupported_type", digest))
            return
        if kind == "pdf" and not item.data.startswith(b"%PDF-"):
            manifest.skipped.append(SkipRecord(name, "magic_mismatch", digest))
            return
        if kind == "docx" and not item.data.startswith(b"PK"):
            manifest.skipped.append(SkipRecord(name, "magic_mismatch", digest))
            return
        if kind == "text":
            try:
                item.data.decode("utf-8")
            except UnicodeDecodeError:
                manifest.skipped.append(SkipRecord(name, "magic_mismatch", digest))
                return
        manifest.files.append(self._record(session_dir, name, item.data, kind))

    def _extract_zip(
        self,
        data: bytes,
        archive_name: str,
        session_dir: Path,
        manifest: UploadManifest,
    ) -> None:
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as archive:
                infos = archive.infolist()
                if len(infos) > self.limits.max_files:
                    manifest.skipped.append(SkipRecord(archive_name, "file_count_limit"))
                    return
                total = 0
                compressed_total = max(1, sum(info.compress_size for info in infos))
                declared = sum(info.file_size for info in infos)
                if declared / compressed_total > self.limits.max_compression_ratio:
                    manifest.skipped.append(SkipRecord(archive_name, "ratio_limit"))
                    return
                seen: set[str] = set()
                for info in infos:
                    if info.is_dir():
                        continue
                    relative = info.filename
                    try:
                        relative = safe_member_path(relative)
                    except ValueError as exc:
                        manifest.skipped.append(SkipRecord(info.filename, str(exc)))
                        continue
                    mode = info.external_attr >> 16
                    unsafe_mode = any(
                        (
                            stat.S_ISLNK(mode),
                            stat.S_ISCHR(mode),
                            stat.S_ISBLK(mode),
                            stat.S_ISFIFO(mode),
                            stat.S_ISSOCK(mode),
                        )
                    )
                    if unsafe_mode:
                        manifest.skipped.append(SkipRecord(relative, "unsafe_member"))
                        continue
                    if info.flag_bits & 0x1:
                        manifest.skipped.append(SkipRecord(relative, "encrypted_member"))
                        continue
                    if info.compress_type not in {zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED}:
                        manifest.skipped.append(SkipRecord(relative, "unsupported_compression"))
                        continue
                    if info.file_size > self.limits.max_file_bytes:
                        manifest.skipped.append(SkipRecord(relative, "size_limit"))
                        continue
                    total += info.file_size
                    if total > self.limits.max_extracted_bytes:
                        manifest.skipped.append(SkipRecord(relative, "total_size_limit"))
                        return
                    ratio = info.file_size / max(1, info.compress_size)
                    if ratio > self.limits.max_compression_ratio:
                        manifest.skipped.append(SkipRecord(relative, "ratio_limit"))
                        continue
                    key = relative.lower()
                    if key in seen:
                        manifest.skipped.append(SkipRecord(relative, "duplicate_path"))
                        continue
                    seen.add(key)
                    if _extension(relative) in ARCHIVE_EXTENSIONS:
                        manifest.skipped.append(SkipRecord(relative, "nested_archive_limit"))
                        continue
                    try:
                        with archive.open(info) as handle:
                            payload = handle.read(self.limits.max_file_bytes + 1)
                    except (zipfile.BadZipFile, RuntimeError, OSError):
                        manifest.skipped.append(SkipRecord(relative, "malformed_archive"))
                        continue
                    if len(payload) > self.limits.max_file_bytes:
                        manifest.skipped.append(SkipRecord(relative, "size_limit"))
                        continue
                    manifest.files.append(self._record(session_dir, relative, payload, "text"))
        except (zipfile.BadZipFile, OSError):
            manifest.skipped.append(SkipRecord(archive_name, "malformed_archive"))

    def _extract_tar(
        self,
        data: bytes,
        archive_name: str,
        session_dir: Path,
        manifest: UploadManifest,
    ) -> None:
        try:
            with tarfile.open(fileobj=io.BytesIO(data), mode="r:*") as archive:
                members = archive.getmembers()
                if len(members) > self.limits.max_files:
                    manifest.skipped.append(SkipRecord(archive_name, "file_count_limit"))
                    return
                total = 0
                ratio = sum(member.size for member in members) / max(1, len(data))
                if ratio > self.limits.max_compression_ratio:
                    manifest.skipped.append(SkipRecord(archive_name, "ratio_limit"))
                    return
                seen: set[str] = set()
                for member in members:
                    if member.isdir():
                        continue
                    if not member.isfile():
                        manifest.skipped.append(SkipRecord(member.name, "unsafe_member"))
                        continue
                    try:
                        relative = safe_member_path(member.name)
                    except ValueError as exc:
                        manifest.skipped.append(SkipRecord(member.name, str(exc)))
                        continue
                    if member.size > self.limits.max_file_bytes:
                        manifest.skipped.append(SkipRecord(relative, "size_limit"))
                        continue
                    total += member.size
                    if total > self.limits.max_extracted_bytes:
                        manifest.skipped.append(SkipRecord(relative, "total_size_limit"))
                        return
                    key = relative.lower()
                    if key in seen:
                        manifest.skipped.append(SkipRecord(relative, "duplicate_path"))
                        continue
                    seen.add(key)
                    if _extension(relative) in ARCHIVE_EXTENSIONS:
                        manifest.skipped.append(SkipRecord(relative, "nested_archive_limit"))
                        continue
                    handle = archive.extractfile(member)
                    if handle is None:
                        manifest.skipped.append(SkipRecord(relative, "unsafe_member"))
                        continue
                    try:
                        payload = handle.read(self.limits.max_file_bytes + 1)
                    except (tarfile.TarError, OSError):
                        manifest.skipped.append(SkipRecord(relative, "malformed_archive"))
                        continue
                    if len(payload) > self.limits.max_file_bytes:
                        manifest.skipped.append(SkipRecord(relative, "size_limit"))
                        continue
                    manifest.files.append(self._record(session_dir, relative, payload, "text"))
        except (tarfile.TarError, OSError):
            manifest.skipped.append(SkipRecord(archive_name, "malformed_archive"))

    def _save_manifest(
        self, manifest: UploadManifest, *, owner: dict[str, str] | None = None
    ) -> Path:
        path = self.root / manifest.session_id / "manifest.json"
        path.write_text(json.dumps(manifest.as_dict(), indent=2, sort_keys=True), encoding="utf-8")
        path.chmod(0o600)
        if owner is not None:
            owner_path = self.root / manifest.session_id / "owner.json"
            owner_path.write_text(json.dumps(owner, indent=2, sort_keys=True), encoding="utf-8")
            owner_path.chmod(0o600)
        return path

    def _owner(self, session_id: str) -> dict[str, str] | None:
        path = self.root / session_id / "owner.json"
        if not path.exists():
            return None
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        if not isinstance(data, dict):
            return None
        return {str(k): str(v) for k, v in data.items() if isinstance(v, str)}

    def _owned(self, session_id: str, workspace_id: str | None) -> bool:
        if workspace_id is None:
            return True
        owner = self._owner(session_id)
        if owner is None:
            return False
        return owner.get("workspace_id") == workspace_id

    def list_sessions(self, *, workspace_id: str | None = None) -> list[str]:
        sessions = sorted(path.name for path in self.root.iterdir() if path.is_dir())
        if workspace_id is None:
            return sessions
        return [session_id for session_id in sessions if self._owned(session_id, workspace_id)]

    def list_manifest(
        self, session_id: str, *, workspace_id: str | None = None
    ) -> UploadManifest | None:
        if not SESSION_RE.match(session_id):
            return None
        if not self._owned(session_id, workspace_id):
            return None
        path = self.root / session_id / "manifest.json"
        if not path.exists():
            return None
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        return UploadManifest(
            session_id=str(data.get("session_id", session_id)),
            files=[ManifestFile(**item) for item in data.get("files", [])],
            skipped=[SkipRecord(**item) for item in data.get("skipped", [])],
        )

    def explain(self, session_id: str, *, workspace_id: str | None = None) -> UploadManifest | None:
        return self.list_manifest(session_id, workspace_id=workspace_id)

    def delete_session(self, session_id: str, *, workspace_id: str | None = None) -> bool:
        if not SESSION_RE.match(session_id):
            return False
        if not self._owned(session_id, workspace_id):
            return False
        path = self.root / session_id
        if not path.exists() or path.parent != self.root:
            return False
        shutil.rmtree(path)
        return True
