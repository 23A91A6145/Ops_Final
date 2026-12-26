from __future__ import annotations

from pathlib import Path

import pytest
from fastapi import FastAPI
from httpx import AsyncClient

from ops.config import VerifierConfig
from ops.providers.urls import validate_base_url
from ops.router.classifier import Classification, TaskType
from ops.verifier.runner import Verifier


def test_provider_url_validation_rejects_ssrf_targets() -> None:
    validate_base_url("https://api.example.com/v1")
    validate_base_url("http://127.0.0.1:11434/v1")
    for value in (
        "file:///etc/passwd",
        "http://169.254.169.254/latest/meta-data",
        "http://user:pass@example.com/v1",
        "http://0.0.0.0:8787/v1",
    ):
        with pytest.raises(ValueError):
            validate_base_url(value)


async def test_studio_security_headers_and_body_limit(client: AsyncClient) -> None:
    response = await client.get("/healthz")
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-frame-options"] == "DENY"
    assert response.headers["referrer-policy"] == "same-origin"

    app_response = await client.get("/app/")
    assert app_response.status_code == 200
    assert "frame-ancestors 'none'" in app_response.headers["content-security-policy"]
    assert "connect-src 'self'" in app_response.headers["content-security-policy"]

    oversized = await client.post(
        "/v1/chat/completions",
        content=b"x" * (2 * 1024 * 1024 + 1),
        headers={"content-type": "application/json"},
    )
    assert oversized.status_code == 413
    assert oversized.json()["error"]["code"] == "body_too_large"


def test_verifier_blocks_path_traversal(tmp_path: Path) -> None:
    verifier = Verifier(VerifierConfig(enabled=True, timeout_seconds=5.0))
    result = verifier.run(tmp_path, ["python", "../escape.py"])
    assert result.passed is False
    assert result.unavailable is True
    assert any("path traversal" in error for error in result.errors)


async def test_analytics_export_does_not_leak_prompt_data(
    app: FastAPI, client: AsyncClient
) -> None:
    state = app.state.gateway
    state.decisions.record(
        request_id="req-secret",
        requested_model="auto",
        classification=Classification(TaskType.TESTS, 1.0, ("test",)),
        candidates=[],
        selected=None,
        reason="test",
        verification={"passed": True},
    )
    signup = await client.post(
        "/v1/ops/auth/signup",
        json={"email": "admin@example.com", "password": "correct horse battery staple"},
    )
    csrf = signup.json()["csrf"]
    await client.put(
        "/v1/ops/studio/settings",
        headers={"x-ops-csrf": csrf},
        json={"telemetry_opt_in": True},
    )
    preview = await client.post(
        "/v1/ops/analytics/export-preview", headers={"x-ops-csrf": csrf}, json={}
    )
    text = preview.text
    assert "sk-" not in text
    assert "write tests" not in text
    assert "req-secret" not in text
    assert "success_by_task_model" in text
