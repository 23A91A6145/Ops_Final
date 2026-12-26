"""Guarded Git operations rooted in a project workspace."""

from __future__ import annotations

import os
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from ops.agents.workspace import Workspace, WorkspaceError

DEFAULT_TIMEOUT_SECONDS = 30.0
CLONE_TIMEOUT_SECONDS = 120.0
MAX_OUTPUT_CHARS = 200_000
MAX_PATHS = 200
_BRANCH_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/-]*$")
_REMOTE_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
_URL_CREDENTIALS = re.compile(r"(https?://)[^/@\\s]+@", re.IGNORECASE)
DESTRUCTIVE_OPERATIONS = {"reset", "clean", "push", "pull"}


class GitError(ValueError):
    """A rejected or failed Git operation."""


@dataclass(frozen=True)
class GitOutput:
    text: str
    truncated: bool
    exit_code: int


def _env() -> dict[str, str]:
    allowed = ("PATH", "HOME", "TMPDIR", "TEMP", "TMP", "LANG", "LC_ALL", "USER", "LOGNAME")
    env = {name: os.environ[name] for name in allowed if os.environ.get(name)}
    env.update(
        {
            "GIT_TERMINAL_PROMPT": "0",
            "GIT_PAGER": "cat",
            "PAGER": "cat",
            "LC_ALL": "C",
            "GIT_OPTIONAL_LOCKS": "0",
            "GIT_CONFIG_NOSYSTEM": "1",
        }
    )
    return env


def _redact(text: str) -> str:
    return _URL_CREDENTIALS.sub(r"\1***@", text)


def _run(
    args: list[str],
    *,
    timeout: float = DEFAULT_TIMEOUT_SECONDS,
    check: bool = True,
    cwd: Path | None = None,
) -> GitOutput:
    try:
        completed = subprocess.run(
            ["git", "-c", "core.hooksPath=/dev/null", "-c", "core.fsmonitor=false", *args],
            cwd=cwd,
            env=_env(),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            shell=False,
            close_fds=True,
            timeout=timeout,
            check=False,
            text=True,
            errors="replace",
        )
    except subprocess.TimeoutExpired as exc:
        output = exc.output or ""
        if isinstance(output, bytes):
            output = output.decode("utf-8", errors="replace")
        raise GitError(f"git command timed out after {timeout:g}s") from exc
    except OSError as exc:
        raise GitError("git executable is unavailable") from exc
    raw = completed.stdout or ""
    truncated = len(raw) > MAX_OUTPUT_CHARS
    text = _redact(raw[-MAX_OUTPUT_CHARS:])
    if check and completed.returncode != 0:
        detail = text.strip()[:600] or f"git {args[0] if args else 'command'} failed"
        raise GitError(detail)
    return GitOutput(text, truncated, int(completed.returncode))


def validate_branch(branch: str) -> str:
    value = str(branch or "").strip()
    if (
        not value
        or len(value) > 200
        or not _BRANCH_RE.match(value)
        or ".." in value
        or "//" in value
        or "@{" in value
        or value.endswith((".", ".lock", "/"))
        or "/." in value
    ):
        raise GitError("invalid branch name")
    return value


def validate_remote(remote: str) -> str:
    value = str(remote or "").strip()
    if not value:
        value = "origin"
    if len(value) > 100 or not _REMOTE_RE.match(value):
        raise GitError("invalid remote name")
    return value


def validate_clone_url(url: str) -> str:
    value = str(url or "").strip()
    if not value or len(value) > 2048 or any(ord(ch) < 32 for ch in value):
        raise GitError("invalid repository URL")
    parsed = urlparse(value)
    if parsed.scheme.lower() not in {"https", "file"}:
        raise GitError("clone URL must use https:// or file://")
    if parsed.username is not None or parsed.password is not None:
        raise GitError("credentials in clone URLs are not allowed")
    if parsed.scheme.lower() == "https":
        if not parsed.hostname or parsed.hostname.startswith("-"):
            raise GitError("clone URL must include a valid host")
    elif parsed.scheme.lower() == "file":
        if not parsed.path.startswith("/"):
            raise GitError("file clone URL must be absolute")
    return value


class GitWorkspace:
    """Run a fixed set of Git commands inside one project root."""

    def __init__(self, root: str | Path) -> None:
        try:
            self.workspace = Workspace(Path(root))
        except WorkspaceError as exc:
            raise GitError(str(exc)) from exc
        self.root = self.workspace.root

    def _git(
        self,
        args: list[str],
        *,
        timeout: float = DEFAULT_TIMEOUT_SECONDS,
        check: bool = True,
    ) -> GitOutput:
        return _run(["-C", str(self.root), *args], timeout=timeout, check=check)

    def repo_root(self) -> Path:
        output = self._git(["rev-parse", "--show-toplevel"])
        text = output.text.strip()
        if not text:
            raise GitError("not a Git repository")
        top = Path(text).resolve()
        if top != self.root:
            raise GitError("project root is not the Git repository root")
        return top

    def is_repo(self) -> bool:
        try:
            self.repo_root()
        except GitError:
            return False
        return True

    def branch(self) -> str:
        self.repo_root()
        current = self._git(["branch", "--show-current"]).text.strip()
        if current:
            return current
        head = self._git(["rev-parse", "--short", "HEAD"], check=False)
        return head.text.strip() if head.exit_code == 0 else ""

    def _path(self, raw: str) -> str:
        text = str(raw or "").strip()
        if not text:
            raise GitError("path is required")
        try:
            target = self.workspace.resolve(text)
        except WorkspaceError as exc:
            raise GitError(str(exc)) from exc
        rel = self.workspace.relative(target)
        if Workspace.is_secret_path(rel):
            raise GitError("secret-bearing paths are not allowed in Git operations")
        return rel

    def status(self) -> dict[str, Any]:
        try:
            self.repo_root()
        except GitError as exc:
            message = str(exc).lower()
            if "not a git repository" in message or "not the git repository root" in message:
                return {
                    "repository": False,
                    "root": str(self.root),
                    "reason": str(exc),
                    "branch": "",
                    "detached": False,
                    "clean": True,
                    "changes": [],
                }
            raise
        branch = self.branch()
        output = self._git(["status", "--porcelain=v1", "-z", "--untracked-files=all"])
        changes: list[dict[str, Any]] = []
        tokens = output.text.split("\0")
        index = 0
        while index < len(tokens):
            token = tokens[index]
            index += 1
            if len(token) < 4:
                continue
            xy = token[:2]
            path = token[3:]
            if xy[0] in {"R", "C"} or xy[1] in {"R", "C"}:
                if index < len(tokens) and tokens[index]:
                    index += 1
            changes.append(
                {
                    "path": path,
                    "status": xy.strip() or "??",
                    "index_status": xy[0],
                    "worktree_status": xy[1],
                    "staged": xy[0] not in {" ", "?", "!"},
                    "unstaged": xy[1] not in {" ", "?", "!"},
                    "untracked": xy == "??",
                }
            )
        return {
            "repository": True,
            "root": str(self.root),
            "branch": branch,
            "detached": not bool(branch),
            "clean": not changes,
            "changes": changes,
        }

    def diff(self, path: str | None = None, *, staged: bool = False) -> dict[str, Any]:
        self.repo_root()
        args = ["diff", "--no-color"]
        target: str | None = None
        if path and str(path).strip() not in {"", "."}:
            target = self._path(str(path))
        if staged:
            args.append("--cached")
        if target:
            args.extend(["--", target])
        output = self._git(args)
        return {
            "path": target,
            "staged": staged,
            "diff": output.text,
            "truncated": output.truncated,
        }

    def stage(self, paths: list[str]) -> dict[str, Any]:
        self.repo_root()
        if not paths or len(paths) > MAX_PATHS:
            raise GitError("provide between 1 and 200 paths to stage")
        normalized: list[str] = []
        for raw in paths:
            rel = self._path(raw)
            if rel == ".":
                normalized.append(".")
            elif rel not in normalized:
                normalized.append(rel)
        self._git(["add", "--", *normalized])
        return self.status()

    def commit(self, message: str) -> dict[str, Any]:
        self.repo_root()
        text = str(message or "").strip()
        if not text or len(text) > 2000 or "\x00" in text:
            raise GitError("commit message must be 1-2000 characters")
        output = self._git(["commit", "-m", text])
        return {
            "committed": True,
            "message": text,
            "output": output.text,
            "truncated": output.truncated,
            "status": self.status(),
        }

    def local_branches(self) -> list[str]:
        self.repo_root()
        output = self._git(["branch", "--format=%(refname:short)"])
        return sorted(line.strip() for line in output.text.splitlines() if line.strip())

    def operation_args(
        self,
        operation: str,
        *,
        remote: str = "origin",
        branch: str = "",
    ) -> tuple[list[str], str]:
        self.repo_root()
        name = str(operation or "").strip().lower()
        if name not in DESTRUCTIVE_OPERATIONS:
            raise GitError(f"unsupported destructive Git operation: {operation}")
        remote_name = validate_remote(remote)
        target_branch = validate_branch(branch) if branch else ""
        if name == "reset":
            return (
                ["reset", "--hard", "HEAD"],
                "Discard uncommitted changes with git reset --hard HEAD",
            )
        if name == "clean":
            return (
                ["clean", "-fd"],
                "Delete untracked files and directories with git clean -fd",
            )
        if not target_branch:
            target_branch = validate_branch(self.branch())
        if name == "push":
            return (
                ["push", remote_name, target_branch],
                f"Push branch {target_branch} to remote {remote_name}",
            )
        return (
            ["pull", "--ff-only", remote_name, target_branch],
            f"Pull branch {target_branch} from remote {remote_name}",
        )

    def run_operation(
        self,
        operation: str,
        *,
        remote: str = "origin",
        branch: str = "",
    ) -> dict[str, Any]:
        args, summary = self.operation_args(operation, remote=remote, branch=branch)
        output = self._git(args, timeout=CLONE_TIMEOUT_SECONDS)
        return {
            "operation": str(operation).strip().lower(),
            "summary": summary,
            "output": output.text,
            "truncated": output.truncated,
            "status": self.status(),
        }


def remote_branches(url: str) -> dict[str, Any]:
    value = validate_clone_url(url)
    output = _run(["ls-remote", "--heads", value], timeout=CLONE_TIMEOUT_SECONDS)
    branches: list[str] = []
    for line in output.text.splitlines():
        parts = line.split("\t", 1)
        if len(parts) != 2:
            continue
        ref = parts[1].strip()
        if ref.startswith("refs/heads/"):
            name = ref[len("refs/heads/") :]
            if name:
                branches.append(name)
    return {"url": value, "branches": sorted(set(branches)), "truncated": output.truncated}


def clone_repository(
    workspace_base: str | Path,
    *,
    url: str,
    target: str,
    branch: str | None = None,
) -> dict[str, Any]:
    value = validate_clone_url(url)
    base = Path(workspace_base).resolve()
    if not base.is_dir():
        raise GitError("workspace root does not exist")
    try:
        workspace = Workspace(base)
        destination = workspace.resolve(str(target or "").strip())
    except WorkspaceError as exc:
        raise GitError(str(exc)) from exc
    if destination == base:
        raise GitError("clone target must be a subdirectory of the workspace")
    if destination.exists():
        if not destination.is_dir() or any(destination.iterdir()):
            raise GitError("clone target already exists and is not empty")
    else:
        destination.parent.mkdir(parents=True, exist_ok=True)
    args = ["clone", "--depth", "1"]
    if branch:
        branch_name = validate_branch(branch)
        args.extend(["--branch", branch_name, "--single-branch"])
    args.extend(["--", value, str(destination)])
    output = _run(args, timeout=CLONE_TIMEOUT_SECONDS)
    return {
        "imported": True,
        "root": str(destination),
        "url": value,
        "branch": validate_branch(branch) if branch else "",
        "output": output.text,
        "truncated": output.truncated,
    }
