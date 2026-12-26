from __future__ import annotations

from datetime import UTC, datetime

from fastapi import FastAPI
from httpx import AsyncClient

from ops.analytics.export import build_analytics, build_export_preview, sanitize_preview

PASSWORD = "correct horse battery staple"
EMAIL = "admin@example.com"


def _decision(model: str, task: str, passed: bool, *, switch: bool, email: str = "") -> dict:
    now = datetime.now(UTC)
    return {
        "timestamp": now.isoformat(),
        "session_id": "session-1",
        "classification": {"task_type": task},
        "selected": {"model": model, "provider": "mock"},
        "verification": {"passed": passed},
        "switches": ["mock/weak:rate_limit"] if switch else [],
        "prompt": f"secret prompt {email}",
        "api_key": "sk-live-should-not-export",
    }


def test_analytics_aggregates_and_redacts_before_export() -> None:
    analytics = build_analytics(
        decisions=[
            _decision("mock/strong", "tests", True, switch=False, email="a@example.com"),
            _decision("mock/strong", "tests", False, switch=True),
            _decision("mock/mid", "debug", True, switch=False),
        ],
        quotas=[
            {
                "provider": "mock",
                "model": "mock/strong",
                "requests_used": 5,
                "requests_limit": 10,
                "available": True,
            }
        ],
        forecasts=[],
        savings={"is_estimate": True, "saved_cost_usd": 1.0},
        days=7,
    )
    assert analytics["totals"]["requests"] == 3
    assert analytics["totals"]["verified_attempts"] == 3
    by_task = {row["task_type"]: row for row in analytics["success_by_task_model"]}
    assert by_task["tests"]["attempts"] == 2
    assert analytics["switches_over_time"][0]["switches"] == 1
    assert analytics["quota_utilisation"][0]["utilisation"] == 0.5
    assert analytics["eta_accuracy"]["samples"] == 0

    preview = build_export_preview(analytics, opt_in=True)
    text = str(preview)
    assert "sk-live-should-not-export" not in text
    assert "secret prompt" not in text
    assert "a@example.com" not in text
    assert "success_by_task_model" in preview
    assert preview["redactions"]


def test_sanitize_preview_handles_nested_values_and_emails() -> None:
    payload = {
        "api_key": "secret",
        "nested": [{"authorization": "Bearer x", "note": "mail me at a@example.com"}],
    }
    cleaned = sanitize_preview(payload)
    assert cleaned["api_key"] == "[REDACTED]"
    assert cleaned["nested"][0]["authorization"] == "[REDACTED]"
    assert "[REDACTED_EMAIL]" in cleaned["nested"][0]["note"]


async def _signup(client: AsyncClient) -> str:
    response = await client.post("/v1/ops/auth/signup", json={"email": EMAIL, "password": PASSWORD})
    assert response.status_code == 200, response.text
    return str(response.json()["csrf"])


async def test_analytics_route_requires_auth_and_csrf(client: AsyncClient, app: FastAPI) -> None:
    assert (await client.get("/v1/ops/analytics")).status_code == 401
    csrf = await _signup(client)
    assert (await client.get("/v1/ops/analytics")).status_code == 200
    missing = await client.post("/v1/ops/analytics/export-preview")
    assert missing.status_code == 403
    assert missing.json()["error"]["code"] == "csrf_failed"

    denied = await client.post(
        "/v1/ops/analytics/export-preview", headers={"x-ops-csrf": csrf}, json={}
    )
    assert denied.status_code == 409
    assert denied.json()["error"]["code"] == "telemetry_opt_in_required"

    saved = await client.put(
        "/v1/ops/studio/settings",
        headers={"x-ops-csrf": csrf},
        json={"telemetry_opt_in": True},
    )
    assert saved.status_code == 200
    preview = await client.post(
        "/v1/ops/analytics/export-preview", headers={"x-ops-csrf": csrf}, json={}
    )
    assert preview.status_code == 200
    assert preview.json()["opt_in"] is True
    assert preview.json()["schema"] == "ops.telemetry-preview.v1"
    assert preview.json()["is_estimate"] is True
