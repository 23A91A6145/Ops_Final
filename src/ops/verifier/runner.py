from __future__ import annotations

import os
import shlex
import subprocess
import sys
import tempfile
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ops.config import VerifierConfig
from ops.verifier.parsers import parse_output
from ops.verifier.sandbox import (
    ExecutionPolicy,
    build_bwrap_command,
    is_bwrap_available,
    make_rlimit_preexec,
)

LogFn = Callable[..., None]
_SHELL_METACHARACTERS = set(";&|`$<>\n\r\0")


@dataclass(frozen=True)
class VerifierResult:
    check: str
    command: tuple[str, ...]
    passed: bool
    failed: int
    errors: tuple[str, ...]
    summary: str
    raw_tail: str
    exit_code: int | None = None
    timed_out: bool = False
    unavailable: bool = False
    duration_ms: int = 0
    sandbox_status: str = "not_run"
    failure_reason: str | None = None

    def as_dict(self) -> dict[str, Any]:
        return {
            "check": self.check,
            "command": list(self.command),
            "passed": self.passed,
            "failed": self.failed,
            "errors": list(self.errors),
            "summary": self.summary,
            "raw_tail": self.raw_tail,
            "exit_code": self.exit_code,
            "timed_out": self.timed_out,
            "unavailable": self.unavailable,
            "duration_ms": self.duration_ms,
            "sandbox_status": self.sandbox_status,
            "failure_reason": self.failure_reason,
        }


@dataclass(frozen=True)
class VerificationReport:
    passed: bool
    failed: int
    summary: str
    results: tuple[VerifierResult, ...]
    skipped: bool = False

    def as_dict(self) -> dict[str, Any]:
        return {
            "passed": self.passed,
            "failed": self.failed,
            "summary": self.summary,
            "skipped": self.skipped,
            "results": [item.as_dict() for item in self.results],
        }


class Verifier:
    def __init__(self, config: VerifierConfig, *, logger: LogFn | None = None) -> None:
        self.config = config
        self.logger = logger or (lambda event, **fields: None)

    def _tokenize(self, command: str | Sequence[str]) -> tuple[str, ...]:
        if isinstance(command, str):
            if any(char in _SHELL_METACHARACTERS for char in command):
                raise ValueError("shell metacharacters rejected")
            return tuple(shlex.split(command))
        return tuple(str(item) for item in command)

    def _allowed(self, executable: str) -> bool:
        if not executable:
            return False
        if "/" in executable or os.sep in executable:
            try:
                resolved = str(Path(executable).resolve())
            except OSError:
                return False
            return (
                executable in self.config.allowed_commands
                or resolved in self.config.allowed_commands
            )
        names = {str(Path(item).name) for item in self.config.allowed_commands}
        return executable in names

    def _validate(self, argv: tuple[str, ...], root: Path) -> tuple[str, ...]:
        if not argv:
            return ("empty command",)
        if any(char in token for token in argv for char in _SHELL_METACHARACTERS):
            return ("shell metacharacters rejected",)
        if not self._allowed(argv[0]):
            return (f"executable not allow-listed: {argv[0]}",)
        root_resolved = root.resolve()
        for token in argv[1:]:
            candidate_text = token
            if token.startswith("-"):
                if "=" not in token:
                    continue
                _, candidate_text = token.split("=", 1)
            if "/" not in candidate_text and os.sep not in candidate_text:
                continue
            candidate = Path(candidate_text)
            if candidate.is_absolute() or ".." in candidate.parts:
                return (f"path traversal rejected: {token}",)
            try:
                resolved = (root_resolved / candidate).resolve()
            except OSError:
                return (f"invalid path: {token}",)
            if not resolved.is_relative_to(root_resolved):
                return (f"path outside project root: {token}",)
        return ()

    @staticmethod
    def _env() -> dict[str, str]:
        allowed = ("HOME", "TMPDIR", "LANG", "LC_ALL")
        env: dict[str, str] = {}
        for name in allowed:
            value = os.environ.get(name)
            if value:
                env[name] = value
        interpreter_bin = str(Path(sys.executable).parent)
        inherited_path = os.environ.get("PATH")
        env["PATH"] = (
            os.pathsep.join([interpreter_bin, inherited_path])
            if inherited_path
            else interpreter_bin
        )
        env.update(
            {
                "CI": "1",
                "NO_COLOR": "1",
                "PYTHONIOENCODING": "utf-8",
                "PYTHONDONTWRITEBYTECODE": "1",
            }
        )
        return env

    def default_policy(self) -> ExecutionPolicy:
        return ExecutionPolicy(
            sandbox_required=self.config.sandbox_required,
            network_access=self.config.allow_network,
            workspace_access="rw",
            timeout_seconds=self.config.timeout_seconds,
        )

    @staticmethod
    def _extra_ro_binds() -> list[Path]:
        binds: list[Path] = []
        prefix = Path(sys.prefix).resolve()
        if str(prefix) != "/usr" and prefix.exists():
            binds.append(prefix)
        base_prefix = Path(sys.base_prefix).resolve()
        if str(base_prefix) != "/usr" and base_prefix != prefix and base_prefix.exists():
            binds.append(base_prefix)
        return binds

    def run(
        self,
        root: str | Path,
        command: str | Sequence[str],
        *,
        check: str = "test",
        policy: ExecutionPolicy | None = None,
    ) -> VerifierResult:
        started = time.monotonic()
        active_policy = policy or self.default_policy()
        project_root = Path(root).resolve()
        if not self.config.enabled:
            return VerifierResult(
                check,
                (),
                False,
                1,
                ("verifier disabled",),
                "disabled",
                "",
                unavailable=True,
                sandbox_status="not_run",
            )
        try:
            argv = self._tokenize(command)
        except ValueError as exc:
            return VerifierResult(
                check,
                (),
                False,
                1,
                (str(exc),),
                "blocked",
                "",
                unavailable=True,
                sandbox_status="blocked",
                failure_reason=str(exc),
            )
        errors = self._validate(argv, project_root)
        if errors:
            return VerifierResult(
                check,
                argv,
                False,
                len(errors),
                errors,
                "blocked",
                "",
                unavailable=True,
                sandbox_status="blocked",
                failure_reason=errors[0],
            )
        sandbox_status = "disabled"
        if active_policy.sandbox_required:
            if not is_bwrap_available():
                reason = "sandbox unavailable: bubblewrap namespaces required"
                self.logger("verifier_sandbox_unavailable", check=check, reason=reason)
                return VerifierResult(
                    check,
                    argv,
                    False,
                    1,
                    (reason,),
                    f"{check}: sandbox unavailable",
                    "",
                    unavailable=True,
                    duration_ms=int((time.monotonic() - started) * 1000),
                    sandbox_status="unavailable",
                    failure_reason=reason,
                )
            sandbox_status = "active"
        try:
            with tempfile.TemporaryDirectory(prefix="ops-verify-") as temp_dir:
                env = self._env()
                env["TMPDIR"] = temp_dir
                exec_argv = list(argv)
                preexec = None
                if active_policy.sandbox_required:
                    exec_argv = build_bwrap_command(
                        argv,
                        root=project_root,
                        tmp_dir=temp_dir,
                        allow_network=active_policy.network_access,
                        workspace_access=active_policy.workspace_access,
                        extra_ro_binds=self._extra_ro_binds(),
                        extra_path_dirs=(Path(sys.executable).parent,),
                    )
                    preexec = make_rlimit_preexec(
                        cpu_seconds=active_policy.cpu_seconds,
                        max_file_bytes=active_policy.max_file_bytes,
                        max_open_files=active_policy.max_open_files,
                    )
                completed = subprocess.run(
                    exec_argv,
                    cwd=project_root,
                    env=env,
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    shell=False,
                    close_fds=True,
                    preexec_fn=preexec,
                    timeout=active_policy.timeout_seconds,
                    check=False,
                    text=True,
                    errors="replace",
                )
        except subprocess.TimeoutExpired as exc:
            output = self._as_text(exc.output)[-self.config.max_output_chars :]
            result = VerifierResult(
                check,
                argv,
                False,
                1,
                (f"timeout after {active_policy.timeout_seconds:g}s",),
                f"{check}: timeout",
                output,
                exit_code=None,
                timed_out=True,
                duration_ms=int((time.monotonic() - started) * 1000),
                sandbox_status=sandbox_status,
                failure_reason="timeout",
            )
            self.logger("verifier_timeout", check=check, duration_ms=result.duration_ms)
            return result
        except (OSError, ValueError) as exc:
            result = VerifierResult(
                check,
                argv,
                False,
                1,
                (str(exc)[:200],),
                f"{check}: unavailable",
                "",
                unavailable=True,
                duration_ms=int((time.monotonic() - started) * 1000),
                sandbox_status="failed" if active_policy.sandbox_required else sandbox_status,
                failure_reason=str(exc)[:200],
            )
            self.logger("verifier_unavailable", check=check, reason=str(exc)[:200])
            return result
        raw = self._as_text(completed.stdout)[-self.config.max_output_chars :]
        parsed = parse_output(check, raw, completed.returncode)
        result = VerifierResult(
            check,
            argv,
            parsed.passed,
            parsed.failed,
            parsed.errors,
            parsed.summary,
            raw,
            exit_code=completed.returncode,
            duration_ms=int((time.monotonic() - started) * 1000),
            sandbox_status=sandbox_status,
        )
        self.logger(
            "verifier_result",
            check=check,
            passed=result.passed,
            failed=result.failed,
            exit_code=result.exit_code,
            duration_ms=result.duration_ms,
        )
        return result

    @staticmethod
    def _as_text(value: Any) -> str:
        if value is None:
            return ""
        if isinstance(value, bytes):
            return value.decode("utf-8", errors="replace")
        return str(value)

    def verify_all(
        self,
        root: str | Path,
        commands: Mapping[str, str],
        *,
        checks: Sequence[str] | None = None,
    ) -> VerificationReport:
        selected = list(checks or self.config.default_checks)
        results: list[VerifierResult] = []
        for check in selected:
            command = commands.get(check)
            if command is None:
                results.append(
                    VerifierResult(
                        check,
                        (),
                        False,
                        1,
                        (f"no command configured for {check}",),
                        f"{check}: not configured",
                        "",
                        unavailable=True,
                    )
                )
                continue
            results.append(self.run(root, command, check=check))
        configured = [item for item in results if item.command]
        skipped = not configured
        failed = sum(item.failed for item in configured)
        passed = bool(configured) and all(item.passed for item in configured)
        if skipped:
            summary = "no verification command configured"
        else:
            summary = "; ".join(item.summary for item in results)
        return VerificationReport(passed, failed, summary, tuple(results), skipped)

    def verify_project(
        self,
        root: str | Path,
        *,
        checks: Sequence[str] | None = None,
    ) -> VerificationReport:
        from ops.project.profile import detect_project, load_profile

        project_root = Path(root).resolve()
        try:
            profile = load_profile(project_root)
        except (FileNotFoundError, ValueError):
            profile = detect_project(project_root)
        return self.verify_all(project_root, profile.commands, checks=checks)
