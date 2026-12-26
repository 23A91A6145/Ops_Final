#!/usr/bin/env python3
from __future__ import annotations

import asyncio
import json
import os
import statistics
import tempfile
import time
from pathlib import Path
from typing import Any

import httpx

from ops.config import default_config
from ops.gateway.app import create_app
from ops.gateway.state import GatewayState


def percentile(values: list[float], p: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    idx = int(round((p / 100.0) * (len(ordered) - 1)))
    return float(ordered[max(0, min(idx, len(ordered) - 1))])


async def one(
    client: httpx.AsyncClient,
    method: str,
    url: str,
    *,
    headers: dict[str, str] | None = None,
    json_body: dict[str, Any] | None = None,
) -> dict[str, Any]:
    t0 = time.perf_counter()
    try:
        r = await client.request(method, url, headers=headers, json=json_body)
        elapsed = (time.perf_counter() - t0) * 1000
        return {"status": r.status_code, "ms": elapsed, "ok": r.status_code < 500}
    except Exception as exc:  # noqa: BLE001
        elapsed = (time.perf_counter() - t0) * 1000
        return {"status": 0, "ms": elapsed, "ok": False, "error": type(exc).__name__}


async def run_case(
    name: str,
    client: httpx.AsyncClient,
    method: str,
    url: str,
    *,
    total: int,
    concurrency: int,
    headers: dict[str, str] | None = None,
    json_body: dict[str, Any] | None = None,
) -> dict[str, Any]:
    sem = asyncio.Semaphore(concurrency)
    results: list[dict[str, Any]] = []

    async def worker() -> None:
        async with sem:
            results.append(await one(client, method, url, headers=headers, json_body=json_body))

    started = time.perf_counter()
    await asyncio.gather(*(worker() for _ in range(total)))
    duration = time.perf_counter() - started
    latencies = [r["ms"] for r in results]
    codes: dict[str, int] = {}
    for r in results:
        codes[str(r["status"])] = codes.get(str(r["status"]), 0) + 1
    return {
        "name": name,
        "total": total,
        "concurrency": concurrency,
        "duration_s": round(duration, 4),
        "rps": round(total / duration, 2) if duration else None,
        "success_lt_500": sum(1 for r in results if r["ok"]),
        "failed_5xx_or_transport": sum(1 for r in results if not r["ok"]),
        "http_429": codes.get("429", 0),
        "status_counts": codes,
        "latency_ms": {
            "p50": round(percentile(latencies, 50), 2),
            "p95": round(percentile(latencies, 95), 2),
            "p99": round(percentile(latencies, 99), 2),
            "mean": round(statistics.mean(latencies), 2) if latencies else 0.0,
            "max": round(max(latencies), 2) if latencies else 0.0,
        },
    }


async def main() -> None:
    tmp = Path(tempfile.mkdtemp(prefix="ops-load-"))
    cfg = default_config(mock=True)
    cfg.storage.sqlite = str(tmp / "ops.db")
    cfg.storage.auth = str(tmp / "auth.db")
    cfg.storage.memory = str(tmp / "memory")
    cfg.storage.checkpoints = str(tmp / "checkpoints")
    cfg.storage.uploads = str(tmp / "uploads")
    cfg.storage.index = str(tmp / "index.sqlite")
    cfg.storage.data_hub = str(tmp / "hub.db")
    cfg.storage.router_lab = str(tmp / "router_lab.jsonl")
    cfg.storage.explain_log = str(tmp / "explain.jsonl")
    cfg.storage.bandit_stats = str(tmp / "bandit.json")
    cfg.storage.success_model = str(tmp / "success.json")
    cfg.storage.verification_log = str(tmp / "verify.jsonl")
    cfg.storage.eval_reports = str(tmp / "eval")
    cfg.storage.collector_log = str(tmp / "collector.jsonl")
    cfg.storage.variables = str(tmp / "vars.yaml")
    cfg.storage.research_cache = str(tmp / "research.json")
    cfg.storage.gate = str(tmp / "gate.json")
    cfg.storage.forecast_history = str(tmp / "forecast.jsonl")
    cfg.storage.reports = str(tmp / "reports")
    cfg.storage.priors = str(tmp / "priors.yaml")
    cfg.storage.secret_store = str(tmp / "secrets")
    cfg.storage.metadata_file = str(tmp / "secrets" / "index.json")
    cfg.tasks.workspace_root = str(tmp)
    cfg.auth.local_token_delivery = False
    cfg.auth.pbkdf2_iterations = 1000
    cfg.server.allowed_hosts = ["test"]
    cfg.server.host = "127.0.0.1"
    # keep rate limits enabled but make them observable
    cfg.rate_limit.auth_limit = 1000
    cfg.rate_limit.auth_window_seconds = 60
    cfg.rate_limit.workflow_write_limit = 1000
    cfg.rate_limit.workflow_write_window_seconds = 60
    cfg.rate_limit.memory_write_limit = 1000
    cfg.rate_limit.memory_write_window_seconds = 60
    cfg.rate_limit.api_read_limit = 2000
    cfg.rate_limit.api_read_window_seconds = 60
    cfg.rate_limit.provider_limit = 1000
    cfg.rate_limit.provider_window_seconds = 60
    state = GatewayState(cfg)
    app = create_app(state)
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        signup = await client.post(
            "/v1/ops/auth/signup",
            json={"email": "load@example.com", "password": "correct horse battery staple"},
        )
        signup.raise_for_status()
        csrf = signup.json()["csrf"]
        headers = {"x-ops-csrf": csrf}
        # complete onboarding/workspace context by creating one workflow
        w = await client.post(
            "/v1/ops/workflows",
            headers=headers,
            json={"title": "seed", "goal": "seed", "root": "."},
        )
        w.raise_for_status()

        cases = []
        cases.append(
            await run_case(
                "auth_session_read",
                client,
                "GET",
                "/v1/ops/auth/session",
                total=100,
                concurrency=20,
                headers=headers,
            )
        )
        cases.append(
            await run_case(
                "workflow_list_read",
                client,
                "GET",
                "/v1/ops/workflows?limit=20",
                total=100,
                concurrency=20,
                headers=headers,
            )
        )
        cases.append(
            await run_case(
                "memory_list_read",
                client,
                "GET",
                "/v1/ops/memory/entries?root=.",
                total=100,
                concurrency=20,
                headers=headers,
            )
        )

        # writes (bounded)
        async def create_workflow(i: int) -> dict[str, Any]:
            return await one(
                client,
                "POST",
                "/v1/ops/workflows",
                headers=headers,
                json_body={"title": f"load-{i}", "goal": "g", "root": "."},
            )

        sem = asyncio.Semaphore(10)
        results = []
        started = time.perf_counter()

        async def wworker(i: int) -> None:
            async with sem:
                results.append(await create_workflow(i))

        await asyncio.gather(*(wworker(i) for i in range(40)))
        duration = time.perf_counter() - started
        latencies = [r["ms"] for r in results]
        codes: dict[str, int] = {}
        for r in results:
            codes[str(r["status"])] = codes.get(str(r["status"]), 0) + 1
        cases.append(
            {
                "name": "workflow_create_write",
                "total": 40,
                "concurrency": 10,
                "duration_s": round(duration, 4),
                "rps": round(40 / duration, 2) if duration else None,
                "success_lt_500": sum(1 for r in results if r["ok"]),
                "failed_5xx_or_transport": sum(1 for r in results if not r["ok"]),
                "http_429": codes.get("429", 0),
                "status_counts": codes,
                "latency_ms": {
                    "p50": round(percentile(latencies, 50), 2),
                    "p95": round(percentile(latencies, 95), 2),
                    "p99": round(percentile(latencies, 99), 2),
                    "mean": round(statistics.mean(latencies), 2) if latencies else 0.0,
                    "max": round(max(latencies), 2) if latencies else 0.0,
                },
            }
        )

        # rate-limit behavior case (tight limit)
        state.config.rate_limit.workflow_write_limit = 5
        state.config.rate_limit.workflow_write_window_seconds = 60
        await state.rate_limiter.reset()
        rl_results = []
        started = time.perf_counter()
        for i in range(12):
            rl_results.append(
                await one(
                    client,
                    "POST",
                    "/v1/ops/workflows",
                    headers=headers,
                    json_body={"title": f"rl-{i}", "goal": "g", "root": "."},
                )
            )
        duration = time.perf_counter() - started
        rl_codes: dict[str, int] = {}
        for r in rl_results:
            rl_codes[str(r["status"])] = rl_codes.get(str(r["status"]), 0) + 1
        cases.append(
            {
                "name": "workflow_write_rate_limit_enforced",
                "total": 12,
                "concurrency": 1,
                "duration_s": round(duration, 4),
                "rps": round(12 / duration, 2) if duration else None,
                "success_lt_500": sum(1 for r in rl_results if r["ok"]),
                "failed_5xx_or_transport": sum(1 for r in rl_results if not r["ok"]),
                "http_429": rl_codes.get("429", 0),
                "status_counts": rl_codes,
                "latency_ms": {
                    "p50": round(percentile([r["ms"] for r in rl_results], 50), 2),
                    "p95": round(percentile([r["ms"] for r in rl_results], 95), 2),
                    "p99": round(percentile([r["ms"] for r in rl_results], 99), 2),
                    "mean": round(statistics.mean([r["ms"] for r in rl_results]), 2),
                    "max": round(max([r["ms"] for r in rl_results]), 2),
                },
            }
        )

    report = {
        "environment": {
            "mode": "in-process ASGITransport (no network)",
            "python": os.sys.version.split()[0],
            "db": "sqlite temp file",
            "rate_limit_backend": "in-process fixed-window (not distributed)",
        },
        "cases": cases,
        "limitations": [
            "Not a real network/server load test; measures app+SQLite in-process behavior.",
            "No CPU/memory sampling; no external load tool (k6/locust) used.",
            "Single process only; no multi-instance/distributed rate-limit verification.",
            "No Postgres/provider-network latency included.",
        ],
    }
    out = Path("build/load")
    out.mkdir(parents=True, exist_ok=True)
    (out / "report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    asyncio.run(main())
