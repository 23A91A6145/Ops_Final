from __future__ import annotations

import argparse
import asyncio
import json
import resource
import sys
import tempfile
import time
from pathlib import Path

from httpx import ASGITransport, AsyncClient

from ops.config import default_config
from ops.gateway.app import create_app
from ops.gateway.state import GatewayState


def _config(tmp: Path):
    config = default_config(mock=True)
    for name in (
        "sqlite",
        "secret_store",
        "metadata_file",
        "data_hub",
        "priors",
        "explain_log",
        "bandit_stats",
        "success_model",
        "verification_log",
        "eval_reports",
        "collector_log",
        "variables",
        "uploads",
        "index",
        "checkpoints",
        "memory",
        "research_cache",
        "gate",
        "forecast_history",
        "reports",
        "auth",
        "update_cache",
    ):
        setattr(config.storage, name, str(tmp / name))
    return config


async def _measure(iterations: int) -> list[float]:
    with tempfile.TemporaryDirectory(prefix="ops-perf-") as temporary:
        root = Path(temporary)
        config = _config(root)
        state = GatewayState(config)
        app = create_app(state)
        transport = ASGITransport(app=app)
        samples: list[float] = []
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            for _ in range(iterations):
                started = time.perf_counter()
                response = await client.post(
                    "/v1/chat/completions",
                    json={"model": "auto", "messages": [{"role": "user", "content": "hello"}]},
                )
                samples.append((time.perf_counter() - started) * 1000.0)
                assert response.status_code == 200
        return samples


def _max_rss_mib() -> float:
    status = Path("/proc/self/status")
    if status.exists():
        for line in status.read_text(encoding="utf-8").splitlines():
            if line.startswith("VmHWM:"):
                return int(line.split()[1]) / 1024.0
    rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    divisor = 1024.0 * 1024.0 if sys.platform == "darwin" else 1024.0
    return rss / divisor


def main() -> int:
    parser = argparse.ArgumentParser(description="Record PART_11 performance numbers.")
    parser.add_argument("--iterations", type=int, default=50)
    parser.add_argument("--output", default="docs/reports/part11_performance.json")
    args = parser.parse_args()
    started = time.perf_counter()
    with tempfile.TemporaryDirectory(prefix="ops-start-") as temporary:
        config = _config(Path(temporary))
        state = GatewayState(config)
        create_app(state)
    startup_ms = (time.perf_counter() - started) * 1000.0
    samples = asyncio.run(_measure(max(5, args.iterations)))
    ordered = sorted(samples)
    p95 = ordered[min(len(ordered) - 1, int(0.95 * len(ordered)))]
    max_rss_mib = _max_rss_mib()
    payload = {
        "iterations": len(samples),
        "routing_overhead_p50_ms": round(ordered[len(ordered) // 2], 3),
        "routing_overhead_p95_ms": round(p95, 3),
        "routing_target_ms": 150.0,
        "startup_ms": round(startup_ms, 3),
        "startup_target_ms": 3000.0,
        "max_rss_mib": round(max_rss_mib, 3),
        "memory_target_mib": 300.0,
        "passed": p95 < 150.0 and startup_ms < 3000.0 and max_rss_mib < 300.0,
        "note": "In-process ASGI mock measurement on this host, not a cross-platform guarantee.",
    }
    path = Path(args.output)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(payload, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
