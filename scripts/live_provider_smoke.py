#!/usr/bin/env python3
from __future__ import annotations

import argparse
import asyncio
import json
import os
import tempfile
import time
from pathlib import Path
from typing import Any

from ops.config import default_config
from ops.providers.base import ChatMessage, ChatRequest, ProviderError
from ops.providers.registry import ProviderRegistry
from ops.secrets.store import SecretStore

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "build" / "load" / "live_provider_smoke.json"


def write_report(report: dict[str, Any]) -> None:
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(json.dumps(report, indent=2), encoding="utf-8")


async def run(provider: str, model: str, max_tokens: int) -> dict[str, Any]:
    config = default_config(mock=False)
    provider_config = config.providers.get(provider)
    if provider_config is None:
        raise SystemExit(f"unknown provider: {provider}")
    provider_config.enabled = True
    provider_config.models = [model]
    env_var = provider_config.api_key_env
    if env_var and not os.environ.get(env_var):
        report = {
            "status": "SKIPPED_CREDENTIALS",
            "provider": provider,
            "model": model,
            "api_key_env": env_var,
            "artifact": str(OUTPUT.relative_to(ROOT)),
        }
        write_report(report)
        return report
    with tempfile.TemporaryDirectory(prefix="ops-live-") as td:
        secrets = SecretStore(td)
        registry = ProviderRegistry(config, secrets)
        started = time.monotonic()
        try:
            response = await registry.get(provider).chat(
                ChatRequest(
                    model=model,
                    messages=[ChatMessage(role="user", content="Reply with OK.")],
                    max_tokens=max_tokens,
                ),
                model,
            )
            report = {
                "status": "PASS",
                "provider": provider,
                "model": model,
                "response_model": response.model,
                "provider_model": response.provider_model,
                "latency_seconds": round(time.monotonic() - started, 4),
                "usage": response.usage.model_dump(),
                "attempts": response.attempts,
                "retries": response.retries,
                "artifact": str(OUTPUT.relative_to(ROOT)),
            }
        except ProviderError as exc:
            report = {
                "status": "FAIL",
                "provider": provider,
                "model": model,
                "error_kind": exc.kind,
                "status_code": exc.status_code,
                "latency_seconds": round(time.monotonic() - started, 4),
                "artifact": str(OUTPUT.relative_to(ROOT)),
            }
        finally:
            await registry.aclose()
    write_report(report)
    return report


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--provider", default=os.environ.get("OPS_LIVE_PROVIDER", ""))
    parser.add_argument("--model", default=os.environ.get("OPS_LIVE_MODEL", ""))
    parser.add_argument("--max-tokens", type=int, default=16)
    args = parser.parse_args()
    if not args.provider or not args.model:
        report = {
            "status": "SKIPPED_UNCONFIGURED",
            "provider": args.provider or None,
            "model": args.model or None,
            "required": ["--provider or OPS_LIVE_PROVIDER", "--model or OPS_LIVE_MODEL"],
            "artifact": str(OUTPUT.relative_to(ROOT)),
        }
        write_report(report)
        print(json.dumps(report))
        return 0
    report = asyncio.run(run(args.provider, args.model, args.max_tokens))
    print(json.dumps(report))
    return 0 if report["status"] in {"PASS", "SKIPPED_CREDENTIALS"} else 1


if __name__ == "__main__":
    raise SystemExit(main())
