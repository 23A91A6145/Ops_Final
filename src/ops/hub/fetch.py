from __future__ import annotations

import hashlib
import ipaddress
import json
import re
import socket
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol
from urllib.parse import urljoin, urlsplit
from urllib.robotparser import RobotFileParser

import httpx

ALLOWED_SCHEMES = frozenset({"http", "https"})
DEFAULT_MAX_BYTES = 2_000_000
DEFAULT_CONNECT_TIMEOUT = 5.0
DEFAULT_MAX_REDIRECTS = 3
DEFAULT_CACHE_TTL_SECONDS = 3600.0
DEFAULT_MAX_CACHE_ENTRIES = 256
DEFAULT_MAX_CACHE_BYTES = 20_000_000
_CHUNK_SIZE = 16_384

_REDIRECT_STATUSES = frozenset({301, 302, 303, 307, 308})
_BLOCKED_HOSTS = frozenset(
    {
        "localhost",
        "169.254.169.254",
        "metadata.google.internal",
        "metadata.azure.internal",
        "0.0.0.0",
    }
)
_BLOCKED_HOST_SUFFIXES = (".localhost", ".local", ".internal")
_SENSITIVE_HEADERS = frozenset(
    {
        "authorization",
        "proxy-authorization",
        "cookie",
        "set-cookie",
        "x-api-key",
        "x-auth-token",
    }
)
_SECRET_RE = re.compile(
    r"(?i)(bearer\s+[A-Za-z0-9._\-]+|sk-[A-Za-z0-9._\-]+|"
    r"(?:api[_-]?key|token|password|secret)\s*=\s*[^\s&]+|//[^/@\s]+:[^/@\s]+@)"
)


class FetchError(RuntimeError):
    """Base error raised when a research fetch fails safely."""


class FetchSecurityError(FetchError):
    """Raised when a URL, redirect, DNS answer, peer IP, or body violates policy."""


class FetchTimeoutError(FetchError):
    """Raised when connection or streaming exceeds configured timeout."""


@dataclass(frozen=True)
class FetchResult:
    url: str
    status: int
    raw: bytes
    headers: Mapping[str, str]
    from_cache: bool = False


class Fetcher(Protocol):
    def fetch(self, url: str, *, source_id: str | None = None) -> FetchResult: ...


ResolverFn = Callable[[str, int], Sequence[str]]


def _sanitize_text(text: str) -> str:
    return _SECRET_RE.sub("[REDACTED]", text)[:400]


def _sanitize_headers(headers: Mapping[str, str]) -> dict[str, str]:
    return {key: value for key, value in headers.items() if key.lower() not in _SENSITIVE_HEADERS}


def _default_resolver(host: str, port: int) -> list[str]:
    infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    return [str(info[4][0]) for info in infos if info[4]]


def _is_public_ip(raw_ip: str) -> bool:
    try:
        address = ipaddress.ip_address(raw_ip.split("%", 1)[0])
    except ValueError:
        return False
    if isinstance(address, ipaddress.IPv6Address) and address.ipv4_mapped is not None:
        address = address.ipv4_mapped
    return not (
        address.is_private
        or address.is_loopback
        or address.is_link_local
        or address.is_reserved
        or address.is_multicast
        or address.is_unspecified
        or not address.is_global
    )


def _validate_url(url: str, resolver: ResolverFn) -> tuple[str, list[str]]:
    parts = urlsplit(url)
    if parts.scheme.lower() not in ALLOWED_SCHEMES:
        raise FetchSecurityError(f"unsupported URL scheme: {parts.scheme or 'missing'}")
    if parts.username or parts.password:
        raise FetchSecurityError("URLs containing embedded credentials are not allowed")
    host = parts.hostname
    if not host:
        raise FetchSecurityError("URL must include a hostname")
    lowered = host.lower().rstrip(".")
    if lowered in _BLOCKED_HOSTS or lowered.endswith(_BLOCKED_HOST_SUFFIXES):
        raise FetchSecurityError(f"blocked internal hostname: {lowered}")
    try:
        literal = ipaddress.ip_address(lowered)
    except ValueError:
        literal = None
    if literal is not None:
        if not _is_public_ip(lowered):
            raise FetchSecurityError(f"blocked non-public IP address: {lowered}")
        return url, [lowered]
    port = parts.port or (443 if parts.scheme.lower() == "https" else 80)
    try:
        resolved = list(resolver(lowered, port))
    except OSError as exc:
        raise FetchSecurityError(
            f"DNS resolution failed for {lowered}: {_sanitize_text(str(exc))}"
        ) from exc
    if not resolved:
        raise FetchSecurityError(f"DNS resolution returned no addresses for {lowered}")
    for ip_str in resolved:
        if not _is_public_ip(ip_str):
            raise FetchSecurityError(f"DNS resolved to non-public address for {lowered}")
    return url, resolved


def _verify_peer_ip(response: httpx.Response) -> None:
    """Best-effort DNS rebinding check against the actual connected peer IP."""
    network_stream = response.extensions.get("network_stream")
    if network_stream is None or not hasattr(network_stream, "get_extra_info"):
        return
    peer = network_stream.get_extra_info("peername")
    if isinstance(peer, tuple) and peer and isinstance(peer[0], str):
        if not _is_public_ip(peer[0]):
            raise FetchSecurityError("connected peer resolved to a non-public IP address")


class FixtureFetcher:
    def __init__(self, fixtures: Mapping[str, bytes | str | Path]) -> None:
        self.fixtures = dict(fixtures)

    def fetch(self, url: str, *, source_id: str | None = None) -> FetchResult:
        raw = self.fixtures.get(url)
        if raw is None:
            return FetchResult(url, 404, b"", {})
        if isinstance(raw, Path):
            data = raw.read_bytes()
        elif isinstance(raw, str):
            data = raw.encode("utf-8")
        else:
            data = raw
        return FetchResult(url, 200, data, {"content-type": "application/octet-stream"})


class HttpFetcher:
    def __init__(
        self,
        *,
        user_agent: str,
        timeout: float,
        domain_delay: float,
        burst: int,
        cache_dir: str | Path,
        connect_timeout: float = DEFAULT_CONNECT_TIMEOUT,
        max_bytes: int = DEFAULT_MAX_BYTES,
        allow_redirects: bool = False,
        max_redirects: int = DEFAULT_MAX_REDIRECTS,
        cache_ttl_seconds: float = DEFAULT_CACHE_TTL_SECONDS,
        max_cache_entries: int = DEFAULT_MAX_CACHE_ENTRIES,
        max_cache_bytes: int = DEFAULT_MAX_CACHE_BYTES,
        resolver: ResolverFn | None = None,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self.user_agent = user_agent
        self.timeout = max(0.1, float(timeout))
        self.connect_timeout = max(0.1, float(connect_timeout))
        self.domain_delay = max(0.0, float(domain_delay))
        self.burst = max(1, int(burst))
        self.max_bytes = max(1, int(max_bytes))
        self.allow_redirects = allow_redirects
        self.max_redirects = max(0, int(max_redirects))
        self.cache_ttl_seconds = max(0.0, float(cache_ttl_seconds))
        self.max_cache_entries = max(1, int(max_cache_entries))
        self.max_cache_bytes = max(0, int(max_cache_bytes))
        self._resolver: ResolverFn = resolver or _default_resolver
        self.cache_dir = Path(cache_dir)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self._last: dict[str, float] = {}
        self._burst: dict[str, int] = {}
        self._robots: dict[str, RobotFileParser] = {}
        self.client = httpx.Client(
            timeout=httpx.Timeout(
                connect=self.connect_timeout,
                read=self.timeout,
                write=self.timeout,
                pool=self.connect_timeout,
            ),
            headers={"User-Agent": user_agent},
            follow_redirects=False,
            transport=transport,
        )

    def close(self) -> None:
        self.client.close()

    def _origin(self, url: str) -> str:
        parts = urlsplit(url)
        return f"{parts.scheme.lower()}://{parts.netloc.lower()}"

    def _cache_key(self, url: str) -> str:
        return hashlib.sha256(url.encode("utf-8")).hexdigest()

    def _cache_paths(self, url: str) -> tuple[Path, Path]:
        key = self._cache_key(url)
        return self.cache_dir / f"{key}.cache", self.cache_dir / f"{key}.meta.json"

    def _read_cache_meta(self, meta_path: Path) -> dict[str, Any] | None:
        if not meta_path.exists():
            return None
        try:
            data = json.loads(meta_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        return data if isinstance(data, dict) else None

    def _write_cache(self, url: str, body: bytes, headers: Mapping[str, str]) -> None:
        if len(body) > self.max_bytes or len(body) > self.max_cache_bytes:
            return
        body_path, meta_path = self._cache_paths(url)
        clean = _sanitize_headers(headers)
        lower = {key.lower(): value for key, value in clean.items()}
        meta = {
            "url": url,
            "stored_at": time.time(),
            "size": len(body),
            "etag": lower.get("etag"),
            "last_modified": lower.get("last-modified"),
            "headers": clean,
        }
        body_path.write_bytes(body)
        meta_path.write_text(json.dumps(meta, sort_keys=True), encoding="utf-8")
        self._evict_cache()

    def _touch_cache(self, url: str, headers: Mapping[str, str]) -> None:
        _, meta_path = self._cache_paths(url)
        meta = self._read_cache_meta(meta_path)
        if meta is None:
            return
        lower = {key.lower(): value for key, value in _sanitize_headers(headers).items()}
        meta["stored_at"] = time.time()
        if "etag" in lower:
            meta["etag"] = lower["etag"]
        if "last-modified" in lower:
            meta["last_modified"] = lower["last-modified"]
        meta_path.write_text(json.dumps(meta, sort_keys=True), encoding="utf-8")

    def _evict_cache(self) -> None:
        entries: list[tuple[float, int, Path, Path]] = []
        total_bytes = 0
        for meta_path in self.cache_dir.glob("*.meta.json"):
            body_path = meta_path.with_name(meta_path.name.replace(".meta.json", ".cache"))
            meta = self._read_cache_meta(meta_path)
            if meta is None or not body_path.exists():
                meta_path.unlink(missing_ok=True)
                body_path.unlink(missing_ok=True)
                continue
            size = body_path.stat().st_size
            stored_at = float(meta.get("stored_at", 0.0))
            total_bytes += size
            entries.append((stored_at, size, meta_path, body_path))
        entries.sort(key=lambda item: item[0])
        while entries and (
            len(entries) > self.max_cache_entries or total_bytes > self.max_cache_bytes
        ):
            _, size, meta_path, body_path = entries.pop(0)
            total_bytes -= size
            meta_path.unlink(missing_ok=True)
            body_path.unlink(missing_ok=True)

    def _read_stream_bounded(self, response: httpx.Response, deadline: float) -> bytes:
        length_header = response.headers.get("content-length")
        if length_header:
            try:
                if int(length_header) > self.max_bytes:
                    raise FetchSecurityError("response exceeds configured size limit")
            except ValueError:
                pass
        chunks: list[bytes] = []
        total = 0
        for chunk in response.iter_bytes(chunk_size=_CHUNK_SIZE):
            if time.monotonic() > deadline:
                raise FetchTimeoutError("request timed out while reading response body")
            total += len(chunk)
            if total > self.max_bytes:
                raise FetchSecurityError("response exceeds configured size limit")
            chunks.append(chunk)
        return b"".join(chunks)

    def _robots_for(self, url: str) -> RobotFileParser:
        origin = self._origin(url)
        parser = self._robots.get(origin)
        if parser is None:
            parser = RobotFileParser()
            robots_url = f"{origin}/robots.txt"
            try:
                _validate_url(robots_url, self._resolver)
                deadline = time.monotonic() + self.timeout
                with self.client.stream("GET", robots_url) as response:
                    _verify_peer_ip(response)
                    if response.status_code in _REDIRECT_STATUSES or response.status_code >= 500:
                        parser.parse(["User-agent: *", "Disallow: /"])
                    else:
                        body = self._read_stream_bounded(response, deadline)
                        parser.parse(body.decode("utf-8", errors="replace").splitlines())
            except (httpx.HTTPError, FetchError):
                parser.parse(["User-agent: *", "Disallow: /"])
            self._robots[origin] = parser
        return parser

    def _throttle(self, url: str) -> None:
        origin = self._origin(url)
        now = time.monotonic()
        count = self._burst.get(origin, 0)
        if count >= self.burst:
            wait = self.domain_delay - (now - self._last.get(origin, 0.0))
            if wait > 0:
                time.sleep(wait)
            self._burst[origin] = 0
        self._last[origin] = time.monotonic()
        self._burst[origin] = self._burst.get(origin, 0) + 1

    def _request_headers(self, meta: dict[str, Any] | None) -> dict[str, str]:
        headers: dict[str, str] = {}
        if meta is None:
            return headers
        etag = meta.get("etag")
        last_modified = meta.get("last_modified")
        if isinstance(etag, str) and etag.strip():
            headers["If-None-Match"] = etag.strip()
        if isinstance(last_modified, str) and last_modified.strip():
            headers["If-Modified-Since"] = last_modified.strip()
        return headers

    def fetch(self, url: str, *, source_id: str | None = None) -> FetchResult:
        current_url, _ = _validate_url(url, self._resolver)
        hops = 0
        deadline = time.monotonic() + self.timeout

        while True:
            robots = self._robots_for(current_url)
            if not robots.can_fetch(self.user_agent, current_url):
                return FetchResult(current_url, 403, b"", {})

            body_path, meta_path = self._cache_paths(current_url)
            meta = self._read_cache_meta(meta_path)
            if (
                meta is not None
                and body_path.exists()
                and self.cache_ttl_seconds > 0
                and (time.time() - float(meta.get("stored_at", 0.0))) < self.cache_ttl_seconds
            ):
                cached_headers = meta.get("headers")
                return FetchResult(
                    current_url,
                    200,
                    body_path.read_bytes(),
                    _sanitize_headers(cached_headers if isinstance(cached_headers, dict) else {}),
                    from_cache=True,
                )

            self._throttle(current_url)
            req_headers = self._request_headers(meta if body_path.exists() else None)
            try:
                with self.client.stream("GET", current_url, headers=req_headers) as response:
                    _verify_peer_ip(response)
                    if response.status_code in _REDIRECT_STATUSES:
                        if not self.allow_redirects:
                            raise FetchSecurityError("redirects are disabled by policy")
                        location = response.headers.get("location")
                        if not location:
                            raise FetchSecurityError("redirect response missing Location header")
                        hops += 1
                        if hops > self.max_redirects:
                            raise FetchSecurityError("redirect limit exceeded")
                        next_url = urljoin(current_url, location)
                        current_url, _ = _validate_url(next_url, self._resolver)
                        continue

                    clean_headers = _sanitize_headers(dict(response.headers))
                    if response.status_code == 304 and body_path.exists():
                        self._touch_cache(current_url, clean_headers)
                        return FetchResult(
                            current_url,
                            304,
                            body_path.read_bytes(),
                            clean_headers,
                            from_cache=True,
                        )
                    body = self._read_stream_bounded(response, deadline)
                    if response.status_code == 200:
                        self._write_cache(current_url, body, clean_headers)
                    return FetchResult(current_url, response.status_code, body, clean_headers)
            except httpx.TimeoutException as exc:
                raise FetchTimeoutError(f"request timed out: {_sanitize_text(str(exc))}") from exc
            except httpx.HTTPError as exc:
                raise FetchError(f"HTTP fetch failed: {_sanitize_text(str(exc))}") from exc
