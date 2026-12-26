from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
import time
from pathlib import Path

import pytest

from ops.config import AppConfig
from ops.service import GatewayService, ServiceError

SERVER = """
import json
import sys
from http.server import BaseHTTPRequestHandler, HTTPServer

class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/healthz":
            body = json.dumps({"status": "ok"}).encode()
            self.send_response(200)
            self.send_header("content-type", "application/json")
            self.send_header("content-length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        self.send_response(404)
        self.end_headers()

    def log_message(self, *args):
        return

port = int(sys.argv[1])
HTTPServer(("127.0.0.1", port), Handler).serve_forever()
"""


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _service(config: AppConfig, port: int, tmp_path: Path) -> GatewayService:
    return GatewayService(
        config,
        host="127.0.0.1",
        port=port,
        command=[sys.executable, "-c", SERVER, str(port)],
        cwd=tmp_path,
    )


def test_start_status_and_stop(config: AppConfig, tmp_path: Path) -> None:
    port = _free_port()
    service = _service(config, port, tmp_path)
    started = service.start()
    try:
        assert started.running is True
        assert started.healthy is True
        assert started.pid is not None
        assert service.pid_file.exists()
        assert json.loads(service.pid_file.read_text())["port"] == port
        assert service.status().uptime_seconds is not None
        with pytest.raises(ServiceError, match="already running"):
            service.start()
    finally:
        stopped = service.stop()
    assert stopped.running is False
    assert stopped.pid is not None
    assert stopped.port == port
    assert not service.pid_file.exists()
    assert service.status().running is False


def test_start_refuses_busy_port(config: AppConfig, tmp_path: Path) -> None:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
        listener.bind(("127.0.0.1", 0))
        listener.listen(1)
        port = int(listener.getsockname()[1])
        service = _service(config, port, tmp_path)
        with pytest.raises(ServiceError, match="already in use"):
            service.start()
    assert not service.pid_file.exists()


def test_stale_pid_is_reported_and_replaced(config: AppConfig, tmp_path: Path) -> None:
    service = _service(config, _free_port(), tmp_path)
    service.pid_file.parent.mkdir(parents=True, exist_ok=True)
    service.pid_file.write_text(
        json.dumps({"pid": os.getpid(), "command": ["not-ops"], "host": "127.0.0.1"})
    )
    status = service.status()
    assert status.running is False
    assert status.stale is True
    assert "different process" in status.detail

    fresh = _service(config, _free_port(), tmp_path)
    started = fresh.start()
    try:
        assert started.running is True
    finally:
        fresh.stop()


def test_log_rotation_and_follow_tail(config: AppConfig, tmp_path: Path) -> None:
    config.service.log_max_bytes = 10
    config.service.log_backups = 2
    service = _service(config, _free_port(), tmp_path)
    service.log_file.parent.mkdir(parents=True, exist_ok=True)
    service.log_file.write_text("previous log content\n" * 4, encoding="utf-8")
    started = service.start()
    try:
        assert service.log_file.with_name(f"{service.log_file.name}.1").exists()
        assert started.running is True
    finally:
        service.stop()
    service.log_file.write_text("one\ntwo\nthree\n", encoding="utf-8")
    assert service.tail(2).splitlines() == ["two", "three"]


def test_recorded_mock_follows_pid_metadata(config: AppConfig, tmp_path: Path) -> None:
    service = _service(config, _free_port(), tmp_path)
    service.pid_file.parent.mkdir(parents=True, exist_ok=True)
    service.pid_file.write_text(
        json.dumps({"pid": os.getpid(), "command": ["not-ops"], "mock": True})
    )
    assert service.recorded_mock() is True
    service.pid_file.write_text(json.dumps({"pid": os.getpid(), "command": ["not-ops"]}))
    assert service.recorded_mock() is False


def test_stop_removes_stale_pid_without_signal(config: AppConfig, tmp_path: Path) -> None:
    service = _service(config, _free_port(), tmp_path)
    service.pid_file.parent.mkdir(parents=True, exist_ok=True)
    dead = subprocess.Popen([sys.executable, "-c", "pass"])
    dead.wait(timeout=5)
    service.pid_file.write_text(json.dumps({"pid": dead.pid, "command": ["gone"]}))
    stopped = service.stop()
    assert stopped.running is False
    assert "stale" in stopped.detail
    assert not service.pid_file.exists()
    time.sleep(0)


def _wait_for_server(port: int, timeout: float = 5.0) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.2):
                return
        except OSError:
            time.sleep(0.05)
    raise RuntimeError(f"test server on port {port} did not start")


def test_restart_replaces_process(config: AppConfig, tmp_path: Path) -> None:
    service = _service(config, _free_port(), tmp_path)
    first = service.start()
    try:
        assert first.pid is not None
        restarted = service.restart()
        assert restarted.running is True
        assert restarted.healthy is True
        assert restarted.pid is not None
        assert restarted.pid != first.pid
    finally:
        service.stop()


def test_healthy_unmanaged_instance_is_detected_and_not_killed(
    config: AppConfig, tmp_path: Path
) -> None:
    port = _free_port()
    process = subprocess.Popen(
        [sys.executable, "-c", SERVER, str(port)],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    service = _service(config, port, tmp_path)
    try:
        _wait_for_server(port)
        status = service.status()
        assert status.running is False
        assert status.healthy is True
        assert status.pid is None
        assert "without a pid file" in status.detail
        with pytest.raises(ServiceError, match="healthy OPS gateway"):
            service.start()
        assert not service.pid_file.exists()
        stopped = service.stop()
        assert stopped.running is False
        assert process.poll() is None
    finally:
        process.terminate()
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=5)
