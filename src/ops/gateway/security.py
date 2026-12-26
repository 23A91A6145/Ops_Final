from __future__ import annotations

import base64
import binascii
from urllib.parse import urlsplit

from ops.config import AppConfig

LOOPBACK_HOSTS = {"127.0.0.1", "localhost", "::1", "[::1]"}
LOOPBACK_HOSTNAMES = {"127.0.0.1", "localhost", "::1"}
WILDCARD_HOSTS = {"0.0.0.0", "::", "*", "[::]"}
DEFAULT_PORTS = {"http": 80, "https": 443}


def is_loopback(host: str) -> bool:
    """Return True when a bind host only accepts local connections."""
    return host.strip().lower() in LOOPBACK_HOSTS


def _parse_host(value: str | None) -> tuple[str, int | None] | None:
    if not value or "," in value:
        return None
    text = value.strip()
    if not text:
        return None
    candidate = text if "://" in text else f"//{text}"
    try:
        parsed = urlsplit(candidate)
        hostname = parsed.hostname
        port = parsed.port
    except ValueError:
        return None
    if not hostname:
        return None
    return hostname.lower().rstrip("."), port


def _parse_origin(value: str) -> tuple[str, str, int] | None:
    if not value or value.strip().lower() == "null" or "," in value:
        return None
    try:
        parsed = urlsplit(value.strip())
        scheme = parsed.scheme.lower()
        hostname = parsed.hostname
        port = parsed.port
    except ValueError:
        return None
    if scheme not in DEFAULT_PORTS or not hostname:
        return None
    return scheme, hostname.lower().rstrip("."), port or DEFAULT_PORTS[scheme]


def allowed_hostnames(config: AppConfig) -> set[str]:
    """Return hostnames accepted in the HTTP Host header."""
    hosts = set(LOOPBACK_HOSTNAMES)
    server_host = config.server.host.strip().lower().strip("[]")
    if server_host and server_host not in WILDCARD_HOSTS:
        hosts.add(server_host)
    for item in config.server.allowed_hosts:
        parsed = _parse_host(item)
        if parsed is not None:
            hosts.add(parsed[0])
    return hosts


def request_origin_error(
    config: AppConfig, host_header: str | None, origin_header: str | None
) -> str | None:
    """Return an error when Host or Origin is outside the configured local origin."""
    host = _parse_host(host_header)
    if host is None:
        return "missing or invalid Host header"
    hostname, host_port = host
    if hostname not in allowed_hostnames(config):
        return f"Host header is not allowed: {hostname}"
    if origin_header is None:
        return None
    origin = _parse_origin(origin_header)
    if origin is None:
        return "invalid Origin header"
    _, origin_host, origin_port = origin
    if origin_host != hostname:
        return "cross-origin request blocked"
    if host_port is not None:
        if origin_port != host_port:
            return "cross-origin request blocked"
        return None
    if origin_port not in DEFAULT_PORTS.values():
        return "cross-origin request blocked"
    return None


def binding_error(host: str, password: str | None) -> str | None:
    """Return an error message when a non-loopback bind lacks a password."""
    if is_loopback(host):
        return None
    if not password:
        return (
            f"refusing to bind to {host} without a password; set server.password "
            "in ops.yaml (or keep the default 127.0.0.1) and put the gateway "
            "behind an authenticated tunnel"
        )
    return None


def parse_basic_password(header: str | None) -> str | None:
    """Extract the password from an HTTP Basic Authorization header."""
    if not header or not header.lower().startswith("basic "):
        return None
    encoded = header.split(None, 1)[1].strip()
    try:
        decoded = base64.b64decode(encoded, validate=True).decode("utf-8")
    except (binascii.Error, UnicodeDecodeError, ValueError):
        return None
    _, separator, password = decoded.partition(":")
    return password if separator else None
