from __future__ import annotations

import json
import urllib.error
from pathlib import Path
from typing import Any

from ops.catalog.releases import ReleaseClient


class Response:
    status = 200

    def __init__(self, payload: dict[str, Any], etag: str = '"abc"') -> None:
        self.payload = payload
        self.headers = {"ETag": etag}

    def read(self) -> bytes:
        return json.dumps(self.payload).encode()

    def __enter__(self) -> Response:
        return self

    def __exit__(self, *args: object) -> None:
        return None


def test_newer_release_is_reported_and_cached(tmp_path: Path) -> None:
    calls: list[Any] = []

    def opener(request: Any, timeout: float) -> Response:
        calls.append((request, timeout))
        return Response(
            {
                "tag_name": "v0.2.0",
                "html_url": "https://example.test/releases/v0.2.0",
                "published_at": "2026-01-02T00:00:00Z",
                "body": "Highlights:\n- faster switching",
            }
        )

    client = ReleaseClient(tmp_path / "update.json", repository="acme/ops", opener=opener)
    result = client.check("0.1.0")
    assert result.update_available is True
    assert result.latest_version == "0.2.0"
    assert result.release_url == "https://example.test/releases/v0.2.0"
    assert "faster switching" in result.notes
    assert result.from_cache is False
    assert calls[0][0].get_header("If-none-match") is None
    cache = json.loads((tmp_path / "update.json").read_text())
    assert cache["etag"] == '"abc"'

    def not_modified(request: Any, timeout: float) -> None:
        assert request.get_header("If-none-match") == '"abc"'
        raise urllib.error.HTTPError("https://example.test", 304, "Not Modified", {}, None)

    cached = ReleaseClient(
        tmp_path / "update.json", repository="acme/ops", opener=not_modified
    ).check("0.1.0")
    assert cached.latest_version == "0.2.0"
    assert cached.update_available is True
    assert cached.from_cache is True


def test_rate_limit_uses_cached_data(tmp_path: Path) -> None:
    client = ReleaseClient(
        tmp_path / "update.json",
        repository="acme/ops",
        opener=lambda request, timeout: Response({"tag_name": "v1.0.0"}),
    )
    assert client.check("0.9.0").latest_version == "1.0.0"

    def limited(request: Any, timeout: float) -> None:
        raise urllib.error.HTTPError("https://example.test", 403, "Forbidden", {}, None)

    result = ReleaseClient(tmp_path / "update.json", repository="acme/ops", opener=limited).check(
        "0.9.0"
    )
    assert result.latest_version == "1.0.0"
    assert result.from_cache is True
    assert result.warning is not None
    assert "rate limit" in result.warning


def test_update_check_handles_network_failure(tmp_path: Path) -> None:
    def offline(request: Any, timeout: float) -> None:
        raise OSError("offline")

    result = ReleaseClient(tmp_path / "update.json", opener=offline).check("0.1.0")
    assert result.update_available is False
    assert result.latest_version is None
    assert result.warning is not None
    assert result.as_dict()["auto_download"] is False


def test_current_or_newer_version_has_no_update(tmp_path: Path) -> None:
    client = ReleaseClient(
        tmp_path / "update.json",
        opener=lambda request, timeout: Response({"tag_name": "v0.1.0"}),
    )
    assert client.check("0.1.0").update_available is False
    newer = ReleaseClient(
        tmp_path / "other.json",
        opener=lambda request, timeout: Response({"tag_name": "v0.1.0"}),
    )
    assert newer.check("0.1.1").update_available is False
