from __future__ import annotations

import json
import time
from collections.abc import Callable
from pathlib import Path

import httpx
import pytest

from ops.hub.fetch import FetchSecurityError, FetchTimeoutError, HttpFetcher

PUBLIC_IP = "93.184.216.34"
PUBLIC_IP_2 = "198.51.100.10"


def _make_fetcher(
    tmp_path: Path,
    handler: Callable[[httpx.Request], httpx.Response],
    *,
    resolver: Callable[[str, int], list[str]] | None = None,
    allow_redirects: bool = False,
    max_redirects: int = 3,
    max_bytes: int = 1024,
    timeout: float = 5.0,
    connect_timeout: float = 2.0,
    cache_ttl_seconds: float = 60.0,
    max_cache_entries: int = 10,
    max_cache_bytes: int = 10_000,
    robots_allow: bool = True,
) -> HttpFetcher:
    def default_resolver(host: str, port: int) -> list[str]:
        return [PUBLIC_IP]

    def wrapped(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/robots.txt":
            body = "User-agent: *\nAllow: /\n" if robots_allow else "User-agent: *\nDisallow: /\n"
            return httpx.Response(200, text=body, headers={"content-type": "text/plain"})
        return handler(request)

    return HttpFetcher(
        user_agent="OpsTest/0.1",
        timeout=timeout,
        connect_timeout=connect_timeout,
        domain_delay=0.0,
        burst=10,
        cache_dir=tmp_path / "cache",
        max_bytes=max_bytes,
        allow_redirects=allow_redirects,
        max_redirects=max_redirects,
        cache_ttl_seconds=cache_ttl_seconds,
        max_cache_entries=max_cache_entries,
        max_cache_bytes=max_cache_bytes,
        resolver=resolver or default_resolver,
        transport=httpx.MockTransport(wrapped),
    )


def test_accepts_http_and_https_public_urls(tmp_path: Path) -> None:
    fetcher = _make_fetcher(
        tmp_path,
        lambda req: httpx.Response(
            200,
            content=b"ok",
            headers={"content-type": "text/plain"},
        ),
    )
    try:
        r_http = fetcher.fetch("http://example.com/data")
        r_https = fetcher.fetch("https://example.com/data")
        assert r_http.status == 200 and r_http.raw == b"ok"
        assert r_https.status == 200 and r_https.raw == b"ok"
    finally:
        fetcher.close()


@pytest.mark.parametrize(
    "url",
    [
        "file:///etc/passwd",
        "ftp://example.com/data",
        "gopher://example.com/1",
        "javascript:alert(1)",
        "data:text/plain,hi",
        "https://user:pass@example.com/secret",
        "https:///missing-host",
    ],
)
def test_rejects_unsupported_schemes_credentials_and_missing_host(tmp_path: Path, url: str) -> None:
    fetcher = _make_fetcher(tmp_path, lambda req: httpx.Response(200, content=b"nope"))
    try:
        with pytest.raises(FetchSecurityError) as exc:
            fetcher.fetch(url)
        assert "user:pass" not in str(exc.value)
    finally:
        fetcher.close()


def test_rejects_redirects_by_default(tmp_path: Path) -> None:
    fetcher = _make_fetcher(
        tmp_path,
        lambda req: httpx.Response(
            302,
            headers={"Location": "https://other.example.com/final"},
        ),
    )
    try:
        with pytest.raises(FetchSecurityError, match="redirect"):
            fetcher.fetch("https://example.com/start")
    finally:
        fetcher.close()


def test_rejects_redirect_to_private_or_internal_destination(tmp_path: Path) -> None:
    def handler(req: httpx.Request) -> httpx.Response:
        if req.url.host == "example.com":
            return httpx.Response(
                302,
                headers={"Location": "http://169.254.169.254/latest/meta-data/"},
            )
        return httpx.Response(200, content=b"secret-metadata")

    fetcher = _make_fetcher(tmp_path, handler, allow_redirects=True)
    try:
        with pytest.raises(FetchSecurityError):
            fetcher.fetch("https://example.com/start")
    finally:
        fetcher.close()


def test_follows_validated_public_redirect_and_caps_hops(tmp_path: Path) -> None:
    def handler(req: httpx.Request) -> httpx.Response:
        if req.url.path == "/a":
            return httpx.Response(302, headers={"Location": "/b"})
        if req.url.path == "/b":
            return httpx.Response(200, content=b"final")
        return httpx.Response(302, headers={"Location": "/loop"})

    fetcher = _make_fetcher(tmp_path, handler, allow_redirects=True, max_redirects=2)
    try:
        result = fetcher.fetch("https://example.com/a")
        assert result.status == 200
        assert result.raw == b"final"
        with pytest.raises(FetchSecurityError, match="redirect"):
            fetcher.fetch("https://example.com/loop")
    finally:
        fetcher.close()


@pytest.mark.parametrize(
    "url",
    [
        "http://127.0.0.1/admin",
        "http://[::1]/admin",
        "http://10.0.0.1/internal",
        "http://172.16.0.5/internal",
        "http://192.168.1.1/router",
        "http://169.254.169.254/latest/meta-data",
        "http://0.0.0.0/",
        "http://[::ffff:127.0.0.1]/admin",
        "http://localhost/healthz",
        "http://api.localhost/healthz",
        "http://metadata.google.internal/",
        "http://service.internal/",
    ],
)
def test_rejects_loopback_private_link_local_and_internal_targets(tmp_path: Path, url: str) -> None:
    fetcher = _make_fetcher(tmp_path, lambda req: httpx.Response(200, content=b"internal"))
    try:
        with pytest.raises(FetchSecurityError):
            fetcher.fetch(url)
    finally:
        fetcher.close()


def test_dns_validation_and_rebinding_protection(tmp_path: Path) -> None:
    calls = {"count": 0}

    def rebinding_resolver(host: str, port: int) -> list[str]:
        calls["count"] += 1
        # First two calls validate initial URL and its robots.txt fetch;
        # the redirect hop re-resolves the same host to loopback.
        return [PUBLIC_IP] if calls["count"] <= 2 else ["127.0.0.1"]

    def handler(req: httpx.Request) -> httpx.Response:
        return httpx.Response(302, headers={"Location": "https://rebind.example.com/step2"})

    fetcher = _make_fetcher(
        tmp_path,
        handler,
        resolver=rebinding_resolver,
        allow_redirects=True,
    )
    try:
        with pytest.raises(FetchSecurityError):
            fetcher.fetch("https://rebind.example.com/step1")
        assert calls["count"] >= 2
    finally:
        fetcher.close()

    def mixed_resolver(host: str, port: int) -> list[str]:
        return [PUBLIC_IP, "10.0.0.8"]

    fetcher2 = _make_fetcher(
        tmp_path,
        lambda req: httpx.Response(200, content=b"nope"),
        resolver=mixed_resolver,
    )
    try:
        with pytest.raises(FetchSecurityError):
            fetcher2.fetch("https://dual.example.com/data")
    finally:
        fetcher2.close()


def test_rejects_oversized_content_length_and_streaming_body(tmp_path: Path) -> None:
    def handler(req: httpx.Request) -> httpx.Response:
        if req.url.path == "/header-big":
            return httpx.Response(
                200,
                content=b"tiny",
                headers={"content-length": "999999"},
            )
        return httpx.Response(200, content=b"a" * 3000)

    fetcher = _make_fetcher(tmp_path, handler, max_bytes=512)
    try:
        with pytest.raises(FetchSecurityError, match="size limit"):
            fetcher.fetch("https://example.com/header-big")
        with pytest.raises(FetchSecurityError, match="size limit"):
            fetcher.fetch("https://example.com/stream-big")

        # Verify bounded streaming stops pulling chunks once max_bytes is exceeded.
        pulled = 0

        class _FakeResponse:
            headers: dict[str, str] = {}

            def iter_bytes(self, chunk_size: int = 16_384):
                nonlocal pulled
                for _ in range(10):
                    pulled += 1
                    yield b"x" * 300

        with pytest.raises(FetchSecurityError, match="size limit"):
            fetcher._read_stream_bounded(_FakeResponse(), time.monotonic() + 5.0)  # type: ignore[arg-type]
        assert pulled == 2
    finally:
        fetcher.close()


def test_timeout_error_is_sanitized(tmp_path: Path) -> None:
    def handler(req: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("timed out reading https://user:secret@example.com/doc")

    fetcher = _make_fetcher(tmp_path, handler)
    try:
        with pytest.raises(FetchTimeoutError) as exc:
            fetcher.fetch("https://example.com/doc")
        assert "secret" not in str(exc.value)
    finally:
        fetcher.close()


def test_etag_and_last_modified_conditional_requests(tmp_path: Path) -> None:
    seen_headers: list[dict[str, str]] = []

    def handler(req: httpx.Request) -> httpx.Response:
        seen_headers.append(dict(req.headers))
        if req.headers.get("if-none-match") == '"v1"':
            return httpx.Response(304, headers={"ETag": '"v1"'})
        return httpx.Response(
            200,
            content=b"hello-v1",
            headers={
                "ETag": '"v1"',
                "Last-Modified": "Mon, 21 Dec 2026 00:00:00 GMT",
                "Set-Cookie": "session=secret-cookie",
                "X-Api-Key": "sk-secret-key-123456",
            },
        )

    fetcher = _make_fetcher(tmp_path, handler, cache_ttl_seconds=0.0)
    try:
        first = fetcher.fetch("https://example.com/etag")
        assert first.status == 200
        assert first.raw == b"hello-v1"
        assert "set-cookie" not in {k.lower() for k in first.headers}
        assert "x-api-key" not in {k.lower() for k in first.headers}

        second = fetcher.fetch("https://example.com/etag")
        assert second.status == 304
        assert second.from_cache is True
        assert second.raw == b"hello-v1"
        assert seen_headers[1]["if-none-match"] == '"v1"'
        assert seen_headers[1]["if-modified-since"] == "Mon, 21 Dec 2026 00:00:00 GMT"
    finally:
        fetcher.close()


def test_cache_does_not_send_fake_etag_when_server_omits_etag(tmp_path: Path) -> None:
    seen_headers: list[dict[str, str]] = []

    def handler(req: httpx.Request) -> httpx.Response:
        seen_headers.append(dict(req.headers))
        return httpx.Response(200, content=b"no-etag-body")

    fetcher = _make_fetcher(tmp_path, handler, cache_ttl_seconds=0.0)
    try:
        fetcher.fetch("https://example.com/no-etag")
        fetcher.fetch("https://example.com/no-etag")
        assert "if-none-match" not in seen_headers[1]
        assert "if-modified-since" not in seen_headers[1]
    finally:
        fetcher.close()


def test_cache_ttl_and_eviction_policies(tmp_path: Path) -> None:
    hits = {"count": 0}

    def handler(req: httpx.Request) -> httpx.Response:
        hits["count"] += 1
        return httpx.Response(200, content=f"body-{hits['count']}".encode())

    fetcher = _make_fetcher(
        tmp_path,
        handler,
        cache_ttl_seconds=60.0,
        max_cache_entries=2,
        max_cache_bytes=10_000,
    )
    try:
        r1 = fetcher.fetch("https://example.com/1")
        r1_cached = fetcher.fetch("https://example.com/1")
        assert r1_cached.from_cache is True
        assert r1_cached.raw == r1.raw
        assert hits["count"] == 1

        fetcher.fetch("https://example.com/2")
        fetcher.fetch("https://example.com/3")
        cache_files = list((tmp_path / "cache").glob("*.cache"))
        meta_files = list((tmp_path / "cache").glob("*.meta.json"))
        assert len(cache_files) == 2
        assert len(meta_files) == 2

        # Expire an entry by backdating stored_at.
        meta_path = meta_files[0]
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        meta["stored_at"] = time.time() - 3600.0
        meta_path.write_text(json.dumps(meta), encoding="utf-8")
        refreshed = fetcher.fetch(meta["url"])
        assert refreshed.from_cache is False
        assert hits["count"] == 4
    finally:
        fetcher.close()


def test_error_message_redacts_sensitive_tokens(tmp_path: Path) -> None:
    def handler(req: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("Bearer sk-supersecret999 failed for api_key=abcd1234")

    fetcher = _make_fetcher(tmp_path, handler)
    try:
        with pytest.raises(RuntimeError) as exc:
            fetcher.fetch("https://example.com/err")
        text = str(exc.value)
        assert "sk-supersecret999" not in text
        assert "abcd1234" not in text
    finally:
        fetcher.close()
