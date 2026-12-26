from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from ops import __version__

DEFAULT_REPOSITORY = "ops-local/ops"
MAX_NOTES_CHARS = 20_000


@dataclass(frozen=True)
class ReleaseCheck:
    current_version: str
    latest_version: str | None
    update_available: bool
    release_url: str | None
    published_at: str | None
    notes: str
    checked_at: str
    from_cache: bool
    warning: str | None = None

    def as_dict(self) -> dict[str, Any]:
        return {
            "current_version": self.current_version,
            "latest_version": self.latest_version,
            "update_available": self.update_available,
            "release_url": self.release_url,
            "published_at": self.published_at,
            "notes": self.notes,
            "checked_at": self.checked_at,
            "from_cache": self.from_cache,
            "warning": self.warning,
            "auto_download": False,
        }


class ReleaseClient:
    """Check GitHub Releases without downloading or installing anything."""

    def __init__(
        self,
        cache_file: str | Path = ".ops/update.json",
        *,
        repository: str | None = None,
        timeout: float = 10.0,
        opener: Callable[..., Any] | None = None,
    ) -> None:
        self.repository = repository or os.environ.get("OPS_UPDATE_REPO", DEFAULT_REPOSITORY)
        self.cache_file = Path(cache_file)
        self.timeout = timeout
        self.opener = opener or urllib.request.urlopen

    def check(self, current_version: str = __version__) -> ReleaseCheck:
        checked_at = datetime.now(UTC).isoformat()
        cache = self._load_cache()
        etag = cache.get("etag")
        headers = {
            "Accept": "application/vnd.github+json",
            "User-Agent": f"Ops/{current_version} (+https://github.com/{self.repository})",
            "X-GitHub-Api-Version": "2022-11-28",
        }
        if isinstance(etag, str) and etag:
            headers["If-None-Match"] = etag
        request = urllib.request.Request(
            f"https://api.github.com/repos/{self.repository}/releases/latest",
            headers=headers,
        )
        try:
            with self.opener(request, timeout=self.timeout) as response:
                payload: Any = json.loads(response.read().decode("utf-8"))
                response_etag = _header(response, "ETag")
        except urllib.error.HTTPError as exc:
            try:
                if exc.code == 304:
                    cached = self._from_cache(cache, current_version, checked_at)
                    if cached is not None:
                        return cached
                warning = _http_warning(exc)
                cached = self._from_cache(cache, current_version, checked_at, warning=warning)
                if cached is not None:
                    return cached
                return ReleaseCheck(
                    current_version=current_version,
                    latest_version=None,
                    update_available=False,
                    release_url=None,
                    published_at=None,
                    notes="",
                    checked_at=checked_at,
                    from_cache=False,
                    warning=warning,
                )
            finally:
                exc.close()
        except (OSError, ValueError, urllib.error.URLError) as exc:
            cached = self._from_cache(
                cache, current_version, checked_at, warning=f"update check failed: {exc}"
            )
            if cached is not None:
                return cached
            return ReleaseCheck(
                current_version=current_version,
                latest_version=None,
                update_available=False,
                release_url=None,
                published_at=None,
                notes="",
                checked_at=checked_at,
                from_cache=False,
                warning=f"update check failed: {exc}",
            )
        if not isinstance(payload, dict):
            return ReleaseCheck(
                current_version=current_version,
                latest_version=None,
                update_available=False,
                release_url=None,
                published_at=None,
                notes="",
                checked_at=checked_at,
                from_cache=False,
                warning="GitHub returned an unexpected response",
            )
        latest = str(payload.get("tag_name") or "").strip().lstrip("v") or None
        result = ReleaseCheck(
            current_version=current_version,
            latest_version=latest,
            update_available=bool(latest and _is_newer(latest, current_version)),
            release_url=_optional_str(payload.get("html_url")),
            published_at=_optional_str(payload.get("published_at")),
            notes=str(payload.get("body") or "")[:MAX_NOTES_CHARS],
            checked_at=checked_at,
            from_cache=False,
        )
        self._save_cache(
            {
                "etag": response_etag,
                "checked_at": checked_at,
                "release": result.as_dict(),
            }
        )
        return result

    def _from_cache(
        self,
        cache: dict[str, Any],
        current_version: str,
        checked_at: str,
        *,
        warning: str | None = None,
    ) -> ReleaseCheck | None:
        release = cache.get("release")
        if not isinstance(release, dict):
            return None
        latest = _optional_str(release.get("latest_version"))
        cached_warning = warning or "using cached release data"
        return ReleaseCheck(
            current_version=current_version,
            latest_version=latest,
            update_available=bool(latest and _is_newer(latest, current_version)),
            release_url=_optional_str(release.get("release_url")),
            published_at=_optional_str(release.get("published_at")),
            notes=str(release.get("notes") or "")[:MAX_NOTES_CHARS],
            checked_at=checked_at,
            from_cache=True,
            warning=cached_warning,
        )

    def _load_cache(self) -> dict[str, Any]:
        try:
            value: Any = json.loads(self.cache_file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        return value if isinstance(value, dict) else {}

    def _save_cache(self, payload: dict[str, Any]) -> None:
        self.cache_file.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.cache_file.with_name(f".{self.cache_file.name}.tmp")
        temporary.write_text(json.dumps(payload, sort_keys=True) + "\n", encoding="utf-8")
        os.replace(temporary, self.cache_file)


def _header(response: Any, name: str) -> str | None:
    headers = getattr(response, "headers", None)
    if headers is None:
        return None
    value = headers.get(name)
    return str(value) if value else None


def _http_warning(exc: urllib.error.HTTPError) -> str:
    if exc.code == 403:
        return "GitHub rate limit reached; try again later"
    return f"GitHub returned HTTP {exc.code}"


def _optional_str(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _is_newer(candidate: str, current: str) -> bool:
    candidate_key = _version_key(candidate)
    current_key = _version_key(current)
    if candidate_key == current_key:
        return False
    return candidate_key > current_key


def _version_key(value: str) -> tuple[Any, ...]:
    cleaned = value.strip().lower().lstrip("v")
    main, _, suffix = cleaned.partition("-")
    numbers = tuple(int(item) for item in re.findall(r"\d+", main))
    normalized = numbers + (0,) * (3 - len(numbers))
    prerelease = 0 if not suffix else 1
    suffix_numbers = tuple(int(item) for item in re.findall(r"\d+", suffix))
    return (*normalized[:3], prerelease, suffix_numbers, suffix)
