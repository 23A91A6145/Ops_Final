from __future__ import annotations

import json
import os
import signal
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from ops.config import AppConfig
from ops.gateway.security import binding_error
from ops.paths import is_frozen

_ACTIVE_PROCESSES: dict[int, subprocess.Popen[bytes]] = {}


class ServiceError(RuntimeError):
    """Raised when the managed gateway cannot be started or stopped."""


@dataclass(frozen=True)
class ServiceStatus:
    running: bool
    healthy: bool
    stale: bool
    pid: int | None
    host: str
    port: int
    started_at: str | None
    uptime_seconds: float | None
    pid_file: str
    log_file: str
    detail: str

    def as_dict(self) -> dict[str, Any]:
        return {
            "running": self.running,
            "healthy": self.healthy,
            "stale": self.stale,
            "pid": self.pid,
            "host": self.host,
            "port": self.port,
            "started_at": self.started_at,
            "uptime_seconds": self.uptime_seconds,
            "pid_file": self.pid_file,
            "log_file": self.log_file,
            "detail": self.detail,
        }


class GatewayService:
    """Manage the gateway as a detached, supervised subprocess."""

    def __init__(
        self,
        config: AppConfig,
        *,
        config_path: str | Path | None = None,
        mock: bool = False,
        host: str | None = None,
        port: int | None = None,
        command: list[str] | None = None,
        cwd: str | Path | None = None,
    ) -> None:
        self.config = config
        self.config_path = Path(config_path).resolve() if config_path else None
        self.mock = mock
        self.host = host or config.server.host
        self.port = port or config.server.port
        error = binding_error(self.host, config.server.password)
        if error:
            raise ServiceError(error)
        self.command = command
        self.cwd = Path(cwd).resolve() if cwd else Path.cwd()
        self.pid_file = self._resolve(config.service.pid_file)
        self.log_file = self._resolve(config.service.log_file)

    def _resolve(self, value: str) -> Path:
        path = Path(value)
        return path if path.is_absolute() else (self.cwd / path)

    def status(self) -> ServiceStatus:
        metadata = self._read_metadata()
        if metadata is None:
            if not self._port_available(self.host, self.port) and self._is_healthy(
                self.host, self.port, timeout=self._probe_timeout()
            ):
                return self._status(
                    False,
                    True,
                    False,
                    None,
                    None,
                    f"healthy OPS gateway responding at http://{_url_host(self.host)}:"
                    f"{self.port} without a pid file (unmanaged or foreground instance)",
                    self.host,
                    self.port,
                )
            return self._status(False, False, False, None, None, "stopped")
        pid = _coerce_pid(metadata.get("pid"))
        started_at = metadata.get("started_at")
        host = str(metadata.get("host") or self.host)
        port = _coerce_port(metadata.get("port")) or self.port
        if pid is None:
            return self._status(False, False, True, None, started_at, "invalid pid file")
        alive = _pid_alive(pid)
        command = metadata.get("command")
        if alive and isinstance(command, list) and all(isinstance(item, str) for item in command):
            if not _process_matches(pid, command):
                return self._status(
                    False,
                    False,
                    True,
                    pid,
                    started_at,
                    "pid belongs to a different process; run ops stop only after checking it",
                )
        if not alive:
            return self._status(False, False, True, pid, started_at, "stale pid file")
        healthy = self._is_healthy(host, port)
        uptime = _uptime(started_at)
        detail = "healthy" if healthy else "process running; health check failed"
        return self._status(True, healthy, False, pid, started_at, detail, host, port, uptime)

    def _status(
        self,
        running: bool,
        healthy: bool,
        stale: bool,
        pid: int | None,
        started_at: str | None,
        detail: str,
        host: str | None = None,
        port: int | None = None,
        uptime: float | None = None,
    ) -> ServiceStatus:
        return ServiceStatus(
            running=running,
            healthy=healthy,
            stale=stale,
            pid=pid,
            host=host or self.host,
            port=port or self.port,
            started_at=started_at,
            uptime_seconds=uptime,
            pid_file=str(self.pid_file),
            log_file=str(self.log_file),
            detail=detail,
        )

    def recorded_mock(self) -> bool:
        """Return whether the recorded managed process was started with --mock."""
        metadata = self._read_metadata()
        if metadata is None:
            return self.mock
        return bool(metadata.get("mock", self.mock))

    def port_available(self) -> bool:
        return self._port_available(self.host, self.port)

    def restart(self, *, force: bool = False) -> ServiceStatus:
        """Stop the managed gateway if running, then start it again."""
        self.stop(force=force)
        return self.start()

    def start(self) -> ServiceStatus:
        current = self.status()
        if current.running:
            raise ServiceError(f"gateway is already running (pid {current.pid})")
        if current.healthy and current.pid is None:
            raise ServiceError(
                f"a healthy OPS gateway is already running at "
                f"http://{_url_host(current.host)}:{current.port} without a pid file; "
                "not starting another instance (use it, stop that process, "
                "or choose another --port)"
            )
        if self.pid_file.exists():
            self.pid_file.unlink(missing_ok=True)
        if not self._port_available(self.host, self.port):
            if self._is_healthy(self.host, self.port, timeout=self._probe_timeout()):
                raise ServiceError(
                    f"a healthy OPS gateway is already running at "
                    f"http://{_url_host(self.host)}:{self.port}; not starting another instance "
                    "(use it, stop that process, or choose another --port)"
                )
            raise ServiceError(
                f"port {self.port} on {self.host} is already in use; "
                "choose another port with --port or stop the other process"
            )
        self._rotate_logs()
        self.log_file.parent.mkdir(parents=True, exist_ok=True)
        command = self._command()
        env = os.environ.copy()
        env.setdefault("PYTHONUNBUFFERED", "1")
        env["OPS_SERVICE"] = "1"
        with self.log_file.open("ab", buffering=0) as log:
            try:
                process = subprocess.Popen(
                    command,
                    cwd=str(self.cwd),
                    env=env,
                    stdin=subprocess.DEVNULL,
                    stdout=log,
                    stderr=subprocess.STDOUT,
                    start_new_session=True,
                    close_fds=True,
                )
            except OSError as exc:
                raise ServiceError(f"could not launch gateway: {exc}") from exc
        _ACTIVE_PROCESSES[process.pid] = process
        metadata = {
            "pid": process.pid,
            "host": self.host,
            "port": self.port,
            "started_at": datetime.now(UTC).isoformat(),
            "command": command,
            "config_path": str(self.config_path) if self.config_path else None,
            "mock": self.mock,
            "log_file": str(self.log_file),
        }
        self._write_metadata(metadata)
        deadline = time.monotonic() + self.config.service.start_timeout_seconds
        while time.monotonic() < deadline:
            if process.poll() is not None:
                _ACTIVE_PROCESSES.pop(process.pid, None)
                self.pid_file.unlink(missing_ok=True)
                tail = self.tail(20)
                message = f"gateway exited during startup with code {process.returncode}"
                if tail:
                    message += f"; log tail:\n{tail}"
                raise ServiceError(message)
            if self._is_healthy(self.host, self.port):
                return self.status()
            time.sleep(0.1)
        self._terminate(process.pid, force=True)
        _reap_process(process.pid)
        self.pid_file.unlink(missing_ok=True)
        timeout = self.config.service.start_timeout_seconds
        raise ServiceError(
            f"gateway did not become healthy within {timeout:g}s; see {self.log_file}"
        )

    def stop(self, *, force: bool = False) -> ServiceStatus:
        current = self.status()
        if not current.running:
            self.pid_file.unlink(missing_ok=True)
            reason = "stale pid file removed" if current.stale else "gateway is not running"
            return self._status(False, False, False, None, None, reason)
        assert current.pid is not None
        self._terminate(current.pid, force=force)
        deadline = time.monotonic() + self.config.service.stop_timeout_seconds
        while time.monotonic() < deadline and _pid_alive(current.pid):
            time.sleep(0.1)
        forced = force
        if _pid_alive(current.pid):
            self._terminate(current.pid, force=True)
            forced = True
            time.sleep(0.2)
        if _pid_alive(current.pid):
            raise ServiceError(f"gateway pid {current.pid} did not exit after SIGKILL")
        _reap_process(current.pid)
        self.pid_file.unlink(missing_ok=True)
        detail = "stopped (forced)" if forced else "stopped"
        return self._status(
            False,
            False,
            False,
            current.pid,
            current.started_at,
            detail,
            current.host,
            current.port,
        )

    def logs(self, *, lines: int = 100, follow: bool = False) -> None:
        self.log_file.parent.mkdir(parents=True, exist_ok=True)
        self.log_file.touch(exist_ok=True)
        with self.log_file.open("r", encoding="utf-8", errors="replace") as handle:
            for line in _tail_lines(handle, lines):
                print(line, end="")
            if not follow:
                return
            handle.seek(0, os.SEEK_END)
            try:
                while True:
                    line = handle.readline()
                    if line:
                        print(line, end="", flush=True)
                        continue
                    time.sleep(0.25)
            except KeyboardInterrupt:
                return

    def tail(self, lines: int) -> str:
        if not self.log_file.exists():
            return ""
        with self.log_file.open("r", encoding="utf-8", errors="replace") as handle:
            return "".join(_tail_lines(handle, lines)).strip()

    def _command(self) -> list[str]:
        if self.command is not None:
            return list(self.command)
        if is_frozen():
            command = [sys.executable, "serve"]
        else:
            command = [sys.executable, "-m", "ops.cli.main", "serve"]
        if self.config_path is not None:
            command.extend(["--config", str(self.config_path)])
        if self.mock:
            command.append("--mock")
        if self.host != self.config.server.host:
            command.extend(["--host", self.host])
        if self.port != self.config.server.port:
            command.extend(["--port", str(self.port)])
        return command

    def _rotate_logs(self) -> None:
        maximum = self.config.service.log_max_bytes
        backups = self.config.service.log_backups
        if not self.log_file.exists() or self.log_file.stat().st_size < maximum:
            return
        if backups == 0:
            self.log_file.unlink(missing_ok=True)
            return
        for index in range(backups - 1, 0, -1):
            source = self.log_file.with_name(f"{self.log_file.name}.{index}")
            target = self.log_file.with_name(f"{self.log_file.name}.{index + 1}")
            if source.exists():
                os.replace(source, target)
        os.replace(self.log_file, self.log_file.with_name(f"{self.log_file.name}.1"))

    def _read_metadata(self) -> dict[str, Any] | None:
        if not self.pid_file.exists():
            return None
        try:
            raw = self.pid_file.read_text(encoding="utf-8").strip()
        except OSError:
            return None
        if not raw:
            return None
        try:
            parsed: Any = json.loads(raw)
        except ValueError:
            try:
                return {"pid": int(raw)}
            except ValueError:
                return None
        return parsed if isinstance(parsed, dict) else None

    def _write_metadata(self, metadata: dict[str, Any]) -> None:
        self.pid_file.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.pid_file.with_name(f".{self.pid_file.name}.tmp")
        temporary.write_text(json.dumps(metadata, sort_keys=True) + "\n", encoding="utf-8")
        temporary.chmod(0o600)
        os.replace(temporary, self.pid_file)

    def _probe_timeout(self) -> float:
        return min(self.config.service.health_timeout_seconds, 1.0)

    def _is_healthy(self, host: str, port: int, *, timeout: float | None = None) -> bool:
        url = f"http://{_url_host(host)}:{port}/healthz"
        request = urllib.request.Request(url, headers={"user-agent": "ops-service/0.1"})
        effective_timeout = (
            self.config.service.health_timeout_seconds if timeout is None else timeout
        )
        try:
            with urllib.request.urlopen(  # noqa: S310 - loopback health probe only
                request, timeout=effective_timeout
            ) as response:
                if response.status != 200:
                    return False
                payload: Any = json.loads(response.read().decode("utf-8"))
                return isinstance(payload, dict) and payload.get("status") == "ok"
        except urllib.error.HTTPError as exc:
            exc.close()
            return False
        except (OSError, ValueError, urllib.error.URLError):
            return False

    @staticmethod
    def _port_available(host: str, port: int) -> bool:
        try:
            addresses = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
        except socket.gaierror:
            return False
        for family, socktype, proto, _, address in addresses:
            sock = socket.socket(family, socktype, proto)
            try:
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                sock.bind(address)
            except OSError:
                return False
            finally:
                sock.close()
        return True

    @staticmethod
    def _terminate(pid: int, *, force: bool) -> None:
        sig = getattr(signal, "SIGKILL", signal.SIGTERM) if force else signal.SIGTERM
        try:
            if os.name == "posix":
                os.killpg(pid, sig)
            else:
                os.kill(pid, sig)
        except ProcessLookupError:
            return
        except PermissionError as exc:
            raise ServiceError(f"permission denied signalling gateway pid {pid}") from exc


def _reap_process(pid: int) -> None:
    process = _ACTIVE_PROCESSES.pop(pid, None)
    if process is None:
        return
    try:
        process.wait(timeout=1.0)
    except subprocess.TimeoutExpired:
        pass


def _coerce_pid(value: Any) -> int | None:
    if isinstance(value, bool):
        return None
    try:
        pid = int(value)
    except (TypeError, ValueError):
        return None
    return pid if pid > 0 else None


def _coerce_port(value: Any) -> int | None:
    if isinstance(value, bool):
        return None
    try:
        port = int(value)
    except (TypeError, ValueError):
        return None
    return port if 1 <= port <= 65535 else None


def _pid_alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    stat = Path(f"/proc/{pid}/stat")
    if stat.exists():
        try:
            fields = stat.read_text(encoding="utf-8").split()
        except OSError:
            return True
        if len(fields) > 2 and fields[2] == "Z":
            return False
    return True


def _process_matches(pid: int, expected: list[str]) -> bool:
    cmdline = Path(f"/proc/{pid}/cmdline")
    if not cmdline.exists():
        return True
    try:
        raw = cmdline.read_bytes().decode(errors="replace")
        actual = [item for item in raw.split("\0") if item]
    except OSError:
        return True
    return actual == expected


def _uptime(started_at: Any) -> float | None:
    if not isinstance(started_at, str):
        return None
    try:
        started = datetime.fromisoformat(started_at)
    except ValueError:
        return None
    return max(0.0, (datetime.now(UTC) - started).total_seconds())


def _url_host(host: str) -> str:
    if host in {"0.0.0.0", "::", ""}:
        return "127.0.0.1"
    return f"[{host}]" if ":" in host and not host.startswith("[") else host


def _tail_lines(handle: Any, lines: int) -> list[str]:
    from collections import deque

    count = max(1, lines)
    return list(deque(handle, maxlen=count))
