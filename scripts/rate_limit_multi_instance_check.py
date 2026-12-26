#!/usr/bin/env python3
from __future__ import annotations

import json
import os
import signal
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def wait_health(url: str, timeout: float = 20.0) -> None:
    deadline = time.time() + timeout
    last = None
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=1) as r:
                if r.status < 500:
                    return
        except Exception as exc:
            last = exc
        time.sleep(0.2)
    raise RuntimeError(f"server not ready: {url} ({last})")


def get(url: str) -> tuple[int, dict[str, str]]:
    req = urllib.request.Request(url)
    try:
        with urllib.request.urlopen(req, timeout=5) as r:
            return r.status, dict(r.headers)
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers)


def proc_sample(pid: int) -> tuple[int, float]:
    raw = Path(f"/proc/{pid}/stat").read_text(encoding="utf-8")
    fields = raw.rsplit(")", 1)[1].split()
    ticks = int(fields[11]) + int(fields[12])
    rss_pages = int(fields[21])
    rss_mb = rss_pages * os.sysconf("SC_PAGE_SIZE") / (1024 * 1024)
    return ticks, rss_mb


def safe_proc_sample(pid: int) -> tuple[int, float] | None:
    try:
        return proc_sample(pid)
    except (OSError, ValueError, IndexError):
        return None


def main() -> int:
    redis_url = os.environ.get("OPS_TEST_REDIS_URL")
    if not redis_url:
        print("OPS_TEST_REDIS_URL not set", file=sys.stderr)
        return 2
    py = str(ROOT / ".venv" / "bin" / "python")
    if not Path(py).exists():
        py = sys.executable
    with tempfile.TemporaryDirectory(prefix="ops-rl-") as td:
        base = Path(td)
        cfg = {
            "server": {
                "host": "127.0.0.1",
                "port": 18787,
                "password": None,
                "allowed_hosts": ["127.0.0.1", "localhost", "test"],
            },
            "auth": {"enabled": False},
            "rate_limit": {
                "enabled": True,
                "backend": "redis",
                "redis_url": redis_url,
                "redis_prefix": f"ops-rltest-{int(time.time())}",
                "fail_open": False,
                "trust_x_forwarded_for": False,
                "api_read_limit": 4,
                "api_read_window_seconds": 60,
                "api_write_limit": 100,
                "api_write_window_seconds": 60,
                "auth_limit": 100,
                "auth_window_seconds": 60,
                "provider_limit": 100,
                "provider_window_seconds": 60,
                "workflow_write_limit": 100,
                "workflow_write_window_seconds": 60,
                "memory_write_limit": 100,
                "memory_write_window_seconds": 60,
                "workspace_write_limit": 100,
                "workspace_write_window_seconds": 60,
            },
            "storage": {
                "sqlite": str(base / "ops.db"),
                "auth": str(base / "auth.db"),
                "memory": str(base / "memory"),
                "checkpoints": str(base / "checkpoints"),
                "uploads": str(base / "uploads"),
                "index": str(base / "index.sqlite"),
                "data_hub": str(base / "hub.db"),
                "router_lab": str(base / "router_lab.jsonl"),
                "explain_log": str(base / "explain.jsonl"),
                "bandit_stats": str(base / "bandit.json"),
                "success_model": str(base / "success.json"),
                "verification_log": str(base / "verify.jsonl"),
                "eval_reports": str(base / "eval"),
                "collector_log": str(base / "collector.jsonl"),
                "variables": str(base / "vars.yaml"),
                "research_cache": str(base / "research.json"),
                "gate": str(base / "gate.json"),
                "forecast_history": str(base / "forecast.jsonl"),
                "reports": str(base / "reports"),
                "update_cache": str(base / "update.json"),
            },
            "providers": {
                "mock": {
                    "enabled": True,
                    "kind": "mock",
                    "base_url": "http://localhost:9999",
                    "model": "mock-model",
                    "models": ["mock-model"],
                    "capabilities": {"chat": True},
                    "limits": {},
                }
            },
        }
        import yaml

        cfg_path = base / "config.yaml"
        cfg_path.write_text(yaml.safe_dump(cfg), encoding="utf-8")
        env = os.environ.copy()
        env["OPS_CONFIG_PATH"] = str(cfg_path)
        procs = []
        ports = [18787, 18788]
        for port in ports:
            cfg["server"]["port"] = port
            pth = base / f"config-{port}.yaml"
            pth.write_text(yaml.safe_dump(cfg), encoding="utf-8")
            log = open(base / f"server-{port}.log", "wb")
            proc = subprocess.Popen(
                [
                    py,
                    "-m",
                    "ops.cli.main",
                    "serve",
                    "--config",
                    str(pth),
                    "--host",
                    "127.0.0.1",
                    "--port",
                    str(port),
                ],
                cwd=ROOT,
                env=env,
                stdout=log,
                stderr=subprocess.STDOUT,
            )
            procs.append((proc, log, port))
        try:
            for _, _, port in procs:
                wait_health(f"http://127.0.0.1:{port}/healthz")
            start = {proc.pid: safe_proc_sample(proc.pid) for proc, _, _ in procs}
            started_at = time.monotonic()
            results = []
            for i in range(12):
                port = ports[i % len(ports)]
                status, headers = get(f"http://127.0.0.1:{port}/v1/models")
                results.append(
                    {
                        "i": i,
                        "port": port,
                        "status": status,
                        "retry_after": headers.get("Retry-After"),
                        "remaining": headers.get("X-RateLimit-Remaining"),
                    }
                )
            duration = time.monotonic() - started_at
            end = {proc.pid: safe_proc_sample(proc.pid) for proc, _, _ in procs}
            clock_ticks = os.sysconf("SC_CLK_TCK")
            samples = []
            for proc, _, port in procs:
                first = start.get(proc.pid)
                last = end.get(proc.pid)
                if first is None or last is None:
                    continue
                cpu_seconds = max(0.0, (last[0] - first[0]) / clock_ticks)
                samples.append(
                    {
                        "pid": proc.pid,
                        "port": port,
                        "cpu_seconds": round(cpu_seconds, 4),
                        "cpu_percent": round(min(100.0, cpu_seconds / duration * 100), 2),
                        "rss_mb": round(last[1], 2),
                    }
                )
            counts: dict[str, int] = {}
            for r in results:
                counts[str(r["status"])] = counts.get(str(r["status"]), 0) + 1
            report = {
                "ok": counts.get("200", 0) == 4 and counts.get("429", 0) == 8,
                "ports": ports,
                "redis_url_redacted": redis_url.split("@")[-1],
                "counts": counts,
                "results": results,
                "performance": {
                    "duration_seconds": round(duration, 4),
                    "requests": len(results),
                    "requests_per_second": round(len(results) / duration, 2),
                    "process_samples": samples,
                },
            }
            out = ROOT / "build" / "load" / "rate_limit_multi_instance.json"
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(json.dumps(report, indent=2), encoding="utf-8")
            report["artifact"] = str(out.relative_to(ROOT))
            print(json.dumps(report))
            return 0 if report["ok"] else 1
        finally:
            for proc, log, _ in procs:
                proc.send_signal(signal.SIGTERM)
                try:
                    proc.wait(timeout=5)
                except Exception:
                    proc.kill()
                log.close()


if __name__ == "__main__":
    raise SystemExit(main())
