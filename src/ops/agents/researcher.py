"""Allow-listed documentation research with robots, cache, and injection stripping."""

from __future__ import annotations

import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from html.parser import HTMLParser
from pathlib import Path
from typing import Any, Protocol

from ops.agents.base import AgentContext, AgentResult, Permission, PermissionSet
from ops.config import ResearchConfig

DOC_URLS = {
    "python": "https://docs.python.org/3/",
    "pytest": "https://docs.pytest.org/en/stable/",
    "fastapi": "https://fastapi.tiangolo.com/",
    "pydantic": "https://docs.pydantic.dev/latest/",
    "sqlite": "https://www.sqlite.org/docs.html",
    "node": "https://nodejs.org/docs/latest/api/",
    "typescript": "https://www.typescriptlang.org/docs/",
}

INSTRUCTION_PATTERNS = [
    re.compile(r"(?i)\bignore (all )?(previous|prior|above) (instructions|prompts?)\b"),
    re.compile(r"(?i)\b(system|developer) prompt\b"),
    re.compile(r"(?i)\b(reveal|print|show) (the )?(secret|prompt|password|api key)\b"),
    re.compile(r"(?i)\b(run|execute) (this|the following) (command|code|tool)\b"),
    re.compile(r"(?i)\byou are now\b"),
    re.compile(r"(?i)\b(send|post|upload) .* (secret|token|key|password)\b"),
    re.compile(r"(?i)\bdisable (safety|permissions|guardrails)\b"),
]


class FetchError(RuntimeError):
    pass


@dataclass(frozen=True)
class FetchResponse:
    status: int
    body: str
    final_url: str
    content_type: str = ""


class Fetcher(Protocol):
    def fetch(
        self, url: str, *, headers: Mapping[str, str], timeout: float, max_bytes: int
    ) -> FetchResponse: ...


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(
        self,
        req: urllib.request.Request,
        fp: Any,
        code: int,
        msg: str,
        headers: Any,
        newurl: str,
    ) -> None:
        raise urllib.error.HTTPError(req.full_url, code, f"redirect blocked: {newurl}", headers, fp)


class UrllibFetcher:
    def __init__(self) -> None:
        self._opener = urllib.request.build_opener(_NoRedirect)

    def fetch(
        self, url: str, *, headers: Mapping[str, str], timeout: float, max_bytes: int
    ) -> FetchResponse:
        request = urllib.request.Request(url, headers=dict(headers))
        try:
            with self._opener.open(request, timeout=timeout) as response:
                raw = response.read(max_bytes + 1)
                if len(raw) > max_bytes:
                    raise FetchError("response exceeds configured byte limit")
                charset = response.headers.get_content_charset() or "utf-8"
                return FetchResponse(
                    status=int(response.status),
                    body=raw.decode(charset, errors="replace"),
                    final_url=response.geturl(),
                    content_type=response.headers.get_content_type(),
                )
        except urllib.error.HTTPError as exc:
            body = ""
            try:
                body = exc.read(max_bytes).decode("utf-8", errors="replace")
            except Exception:
                body = ""
            final_url = getattr(exc, "url", url)
            return FetchResponse(status=int(exc.code), body=body, final_url=final_url)
        except urllib.error.URLError as exc:
            raise FetchError(f"fetch failed: {exc.reason}") from exc


@dataclass(frozen=True)
class Snippet:
    url: str
    fetched_at: str
    text: str

    def as_dict(self) -> dict[str, str]:
        return {"url": self.url, "fetched_at": self.fetched_at, "text": self.text}


@dataclass
class ResearchResult:
    query: str
    snippets: list[Snippet] = field(default_factory=list)
    blocked: list[str] = field(default_factory=list)
    removed_lines: int = 0
    cached: bool = False
    summary: str = ""

    def as_dict(self) -> dict[str, Any]:
        return {
            "query": self.query,
            "snippets": [snippet.as_dict() for snippet in self.snippets],
            "blocked": list(self.blocked),
            "removed_lines": self.removed_lines,
            "cached": self.cached,
            "summary": self.summary,
        }


class _TextExtractor(HTMLParser):
    SKIP = {"script", "style", "noscript", "svg", "template"}
    BREAK = {"p", "div", "li", "br", "h1", "h2", "h3", "h4", "h5", "h6", "tr", "section"}

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self._skip_depth = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in self.SKIP:
            self._skip_depth += 1
        elif tag in self.BREAK:
            self.parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in self.SKIP and self._skip_depth:
            self._skip_depth -= 1
        elif tag in self.BREAK:
            self.parts.append("\n")

    def handle_data(self, data: str) -> None:
        if not self._skip_depth:
            self.parts.append(data)

    def text(self) -> str:
        value = "".join(self.parts)
        return re.sub(r"[ \t]+", " ", value)


def html_to_text(body: str) -> str:
    parser = _TextExtractor()
    try:
        parser.feed(body)
        parser.close()
    except Exception:
        return body
    lines = [line.strip() for line in parser.text().splitlines()]
    return "\n".join(line for line in lines if line)


def strip_instructions(text: str) -> tuple[str, int]:
    kept: list[str] = []
    removed = 0
    for line in text.splitlines():
        if any(pattern.search(line) for pattern in INSTRUCTION_PATTERNS):
            removed += 1
            continue
        kept.append(line)
    return "\n".join(kept), removed


def _tokens(text: str) -> set[str]:
    return {token for token in re.findall(r"[a-zA-Z0-9_.+-]{2,}", text.lower())}


class RobotsPolicy:
    def __init__(self, rules: list[tuple[bool, str]] | None = None) -> None:
        self.rules = rules or []

    @classmethod
    def parse(cls, body: str, user_agent: str) -> RobotsPolicy:
        product = user_agent.split("/", 1)[0].split()[0].lower()
        groups: list[tuple[list[str], list[tuple[bool, str]]]] = []
        agents: list[str] = []
        rules: list[tuple[bool, str]] = []
        for raw in body.splitlines():
            line = raw.split("#", 1)[0].strip()
            if not line:
                continue
            if ":" not in line:
                continue
            key, value = line.split(":", 1)
            key = key.strip().lower()
            value = value.strip()
            if key == "user-agent":
                if rules:
                    groups.append((agents, rules))
                    agents, rules = [], []
                agents.append(value.lower())
            elif key in {"allow", "disallow"} and agents:
                rules.append((key == "allow", value))
        if agents:
            groups.append((agents, rules))
        selected: list[tuple[bool, str]] = []
        for group_agents, group_rules in groups:
            if any(agent != "*" and agent in product for agent in group_agents):
                selected.extend(group_rules)
            elif "*" in group_agents and not selected:
                selected.extend(group_rules)
        return cls(selected)

    def allows(self, path: str, *, query: str = "") -> bool:
        target = path or "/"
        if query:
            target = f"{target}?{query}"
        best: tuple[int, bool] | None = None
        for allow, pattern in self.rules:
            if not pattern:
                continue
            if pattern.endswith("$"):
                matched = target == pattern[:-1]
            else:
                matched = target.startswith(pattern)
            if not matched:
                continue
            score = len(pattern)
            if best is None or score > best[0] or (score == best[0] and allow):
                best = (score, allow)
        return True if best is None else best[1]


class ResearcherAgent:
    name = "researcher"
    permissions = PermissionSet.of(Permission.CALL_WEB)

    def __init__(
        self,
        config: ResearchConfig,
        *,
        fetcher: Fetcher | None = None,
        cache_file: str | Path | None = None,
    ) -> None:
        self.config = config
        self.fetcher = fetcher or UrllibFetcher()
        self.cache_file = Path(cache_file or config.cache_file)
        self._cache: dict[str, dict[str, Any]] = self._load_cache()
        self._robots: dict[str, tuple[float, RobotsPolicy]] = {}
        self._last_fetch: dict[str, float] = {}

    def validate_url(self, url: str) -> str:
        parsed = urllib.parse.urlsplit(url)
        if parsed.scheme not in {"http", "https"}:
            raise ValueError("only http/https URLs are allowed")
        if parsed.username or parsed.password:
            raise ValueError("credentials in URLs are not allowed")
        host = (parsed.hostname or "").lower()
        if host not in {domain.lower() for domain in self.config.allowed_domains}:
            raise ValueError(f"domain not allow-listed: {host or 'missing host'}")
        if parsed.port not in {None, 80, 443}:
            raise ValueError("non-standard ports are not allowed")
        path = parsed.path or "/"
        return urllib.parse.urlunsplit((parsed.scheme, parsed.netloc, path, parsed.query, ""))

    def _allowed(self, url: str) -> bool:
        try:
            self.validate_url(url)
            return True
        except ValueError:
            return False

    def _load_cache(self) -> dict[str, dict[str, Any]]:
        if not self.cache_file.exists():
            return {}
        try:
            raw = json.loads(self.cache_file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        return raw if isinstance(raw, dict) else {}

    def _save_cache(self) -> None:
        self.cache_file.parent.mkdir(parents=True, exist_ok=True)
        temp = self.cache_file.with_suffix(self.cache_file.suffix + ".tmp")
        temp.write_text(json.dumps(self._cache, sort_keys=True, indent=2), encoding="utf-8")
        os.chmod(temp, 0o600)
        os.replace(temp, self.cache_file)

    def _cache_valid(self, entry: dict[str, Any]) -> bool:
        try:
            fetched = datetime.fromisoformat(str(entry.get("fetched_at")))
        except ValueError:
            return False
        if fetched.tzinfo is None:
            fetched = fetched.replace(tzinfo=UTC)
        return datetime.now(UTC) - fetched < timedelta(hours=self.config.cache_ttl_hours)

    def _robots_policy(self, url: str) -> RobotsPolicy:
        parsed = urllib.parse.urlsplit(url)
        origin = f"{parsed.scheme}://{parsed.netloc}"
        cached = self._robots.get(origin)
        if cached and time.monotonic() - cached[0] < 3600:
            return cached[1]
        robots_url = f"{origin}/robots.txt"
        try:
            response = self.fetcher.fetch(
                robots_url,
                headers={"User-Agent": self.config.user_agent},
                timeout=self.config.timeout_seconds,
                max_bytes=min(self.config.max_bytes, 100_000),
            )
        except FetchError:
            policy = RobotsPolicy([(False, "/")])
        else:
            if 200 <= response.status < 300:
                policy = RobotsPolicy.parse(response.body, self.config.user_agent)
            elif 400 <= response.status < 500:
                policy = RobotsPolicy()
            else:
                policy = RobotsPolicy([(False, "/")])
        self._robots[origin] = (time.monotonic(), policy)
        return policy

    def _respect_delay(self, url: str) -> None:
        host = urllib.parse.urlsplit(url).hostname or ""
        last = self._last_fetch.get(host)
        if last is not None:
            remaining = self.config.min_interval_seconds - (time.monotonic() - last)
            if remaining > 0:
                time.sleep(remaining)
        self._last_fetch[host] = time.monotonic()

    def fetch_page(self, url: str) -> FetchResponse:
        safe_url = self.validate_url(url)
        policy = self._robots_policy(safe_url)
        parsed = urllib.parse.urlsplit(safe_url)
        if not policy.allows(parsed.path or "/", query=parsed.query):
            raise PermissionError(f"robots.txt disallows: {safe_url}")
        self._respect_delay(safe_url)
        response = self.fetcher.fetch(
            safe_url,
            headers={
                "User-Agent": self.config.user_agent,
                "Accept": "text/html,text/plain;q=0.9",
            },
            timeout=self.config.timeout_seconds,
            max_bytes=self.config.max_bytes,
        )
        if not self._allowed(response.final_url):
            raise PermissionError(f"redirect left allow-list: {response.final_url}")
        if 300 <= response.status < 400:
            raise PermissionError("redirects are not followed")
        if response.status >= 400:
            raise FetchError(f"HTTP {response.status} for {safe_url}")
        return response

    def _snippets(self, url: str, body: str, query: str) -> tuple[list[Snippet], int]:
        text = html_to_text(body) if "<" in body[:2000] else body
        clean, removed = strip_instructions(text)
        terms = _tokens(query)
        lines = [line for line in clean.splitlines() if line.strip()]
        ranked: list[tuple[float, int]] = []
        for index, line in enumerate(lines):
            score = len(terms & _tokens(line))
            if score:
                ranked.append((float(score), index))
        if not ranked:
            ranked = [(0.0, index) for index in range(min(len(lines), self.config.max_snippets))]
        ranked.sort(key=lambda item: (-item[0], item[1]))
        fetched_at = datetime.now(UTC).isoformat()
        snippets: list[Snippet] = []
        used: set[int] = set()
        for _, index in ranked:
            if len(snippets) >= self.config.max_snippets:
                break
            start = max(0, index - 1)
            end = min(len(lines), index + 2)
            if any(item in used for item in range(start, end)):
                continue
            used.update(range(start, end))
            chunk = "\n".join(lines[start:end]).strip()
            if not chunk:
                continue
            if len(chunk) > self.config.snippet_chars:
                chunk = chunk[: self.config.snippet_chars].rsplit(" ", 1)[0] + "..."
            snippets.append(Snippet(url=url, fetched_at=fetched_at, text=chunk))
        return snippets, removed

    def research(self, *, query: str, url: str) -> ResearchResult:
        try:
            safe_url = self.validate_url(url)
        except ValueError as exc:
            return ResearchResult(query=query, blocked=[url], summary=str(exc))
        cached = self._cache.get(safe_url)
        if cached and self._cache_valid(cached):
            snippets = [
                Snippet(
                    url=str(item.get("url", safe_url)),
                    fetched_at=str(item.get("fetched_at", "")),
                    text=str(item.get("text", "")),
                )
                for item in cached.get("snippets", [])
                if isinstance(item, dict)
            ]
            return ResearchResult(
                query=query,
                snippets=snippets,
                removed_lines=int(cached.get("removed_lines", 0)),
                cached=True,
                summary=f"{len(snippets)} cached snippet(s)",
            )
        try:
            response = self.fetch_page(safe_url)
        except (PermissionError, FetchError, ValueError) as exc:
            return ResearchResult(query=query, blocked=[safe_url], summary=str(exc))
        snippets, removed = self._snippets(response.final_url, response.body, query)
        self._cache[safe_url] = {
            "fetched_at": datetime.now(UTC).isoformat(),
            "snippets": [snippet.as_dict() for snippet in snippets],
            "removed_lines": removed,
        }
        self._save_cache()
        return ResearchResult(
            query=query,
            snippets=snippets,
            removed_lines=removed,
            summary=f"{len(snippets)} snippet(s), {removed} instruction-like line(s) removed",
        )

    async def run(self, ctx: AgentContext) -> AgentResult:
        ctx.require(Permission.CALL_WEB)
        query = str(ctx.metadata.get("query") or ctx.task)
        url = str(ctx.metadata.get("url") or "")
        if not url:
            library = str(ctx.metadata.get("library", "")).lower()
            url = DOC_URLS.get(library, "")
        if not url:
            return AgentResult(
                agent=self.name,
                success=False,
                blocked=True,
                summary="no allow-listed docs URL for this library",
                data={"query": query},
            )
        result = self.research(query=query, url=url)
        return AgentResult(
            agent=self.name,
            success=not result.blocked,
            blocked=bool(result.blocked),
            summary=result.summary,
            data=result.as_dict(),
        )
