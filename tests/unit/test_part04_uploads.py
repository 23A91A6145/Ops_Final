from __future__ import annotations

import base64
import io
import json
import tarfile
import zipfile
from pathlib import Path

from ops.config import AppConfig
from ops.uploads.extract import UploadItem, UploadManager


def _zip_file(name: str, payload: bytes, mode: str = "w") -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, mode) as archive:
        archive.writestr(name, payload)
    return buffer.getvalue()


def test_text_upload_creates_manifest_with_hash(config: AppConfig) -> None:
    manager = UploadManager(config)
    manifest = manager.extract([UploadItem("notes.md", b"# Notes\nHello world\n")])
    assert len(manifest.files) == 1
    stored = manifest.files[0]
    assert stored.sha256
    assert stored.source == "upload"
    assert stored.kind == "text"
    assert (manager.root / manifest.session_id / stored.stored_name).exists()


def test_zip_slip_is_rejected_without_writing_outside_sandbox(
    config: AppConfig, tmp_path: Path
) -> None:
    manager = UploadManager(config)
    payload = _zip_file("../../evil.txt", b"do-not-execute")
    manifest = manager.extract([UploadItem("slip.zip", payload)], session_id="slip")
    assert manifest.files == []
    assert manifest.skipped
    assert any(item.reason == "unsafe_path" for item in manifest.skipped)
    assert not (tmp_path / "evil.txt").exists()
    assert not (manager.root / "slip" / "evil.txt").exists()


def test_symlink_tar_member_is_rejected(config: AppConfig) -> None:
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w") as archive:
        info = tarfile.TarInfo("link")
        info.type = tarfile.SYMTYPE
        info.linkname = "../outside"
        archive.addfile(info)
    manager = UploadManager(config)
    manifest = manager.extract([UploadItem("links.tar", buffer.getvalue())], session_id="links")
    assert manifest.files == []
    assert any(item.reason == "unsafe_member" for item in manifest.skipped)


def test_compression_bomb_is_rejected_by_ratio(config: AppConfig) -> None:
    config.uploads.max_compression_ratio = 10.0
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("bomb.txt", b"A" * 200_000)
    manager = UploadManager(config)
    manifest = manager.extract([UploadItem("bomb.zip", buffer.getvalue())], session_id="bomb")
    assert manifest.files == []
    assert any(item.reason == "ratio_limit" for item in manifest.skipped)


def test_nested_archive_is_skipped_with_reason(config: AppConfig) -> None:
    inner = _zip_file("inner.txt", b"nested")
    outer = io.BytesIO()
    with zipfile.ZipFile(outer, "w") as archive:
        archive.writestr("inner.zip", inner)
    manager = UploadManager(config)
    manifest = manager.extract([UploadItem("outer.zip", outer.getvalue())], session_id="outer")
    assert any(item.reason == "nested_archive_limit" for item in manifest.skipped)


def test_upload_api_accepts_base64_json(config: AppConfig) -> None:
    from ops.uploads.api import UploadRequest

    request = UploadRequest(
        files=[
            {
                "name": "data.csv",
                "content_base64": base64.b64encode(b"a,b\n1,2\n").decode("ascii"),
            }
        ]
    )
    manager = UploadManager(config)
    manifest = manager.extract(request.as_items())
    assert len(manifest.files) == 1
    assert "a,b" in json.dumps(manifest.as_dict()) or manifest.files[0].size_bytes == 8
