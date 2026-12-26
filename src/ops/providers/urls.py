"""Provider URL validation for SSRF-sensitive configuration."""

from __future__ import annotations

import ipaddress
from urllib.parse import urlsplit

_BLOCKED_HOSTS = {
    "169.254.169.254",
    "metadata.google.internal",
    "metadata.azure.internal",
    "0.0.0.0",
}


def validate_base_url(url: str | None) -> None:
    if not url:
        return
    parts = urlsplit(url)
    if parts.scheme not in {"http", "https"}:
        raise ValueError("provider base_url must use http or https")
    if parts.username or parts.password:
        raise ValueError("provider base_url must not contain credentials")
    host = parts.hostname
    if not host:
        raise ValueError("provider base_url must include a host")
    lowered = host.lower().rstrip(".")
    if lowered in _BLOCKED_HOSTS:
        raise ValueError(f"provider base_url host is blocked: {host}")
    try:
        address = ipaddress.ip_address(lowered)
    except ValueError:
        return
    if (
        address.is_link_local
        or address.is_multicast
        or address.is_unspecified
        or address.is_reserved
    ):
        raise ValueError(f"provider base_url address is blocked: {host}")
