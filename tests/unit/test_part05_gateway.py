from __future__ import annotations

import json
import sys
from pathlib import Path

from ops.config import AppConfig
from ops.gateway.app import create_app
from ops.gateway.state import GatewayState
from ops.project.profile import detect_project, save_profile
from ops.verifier.runner import Verifier

CHAT = {
    "model": "auto",
    "messages": [{"role": "user", "content": "Add unit tests for the router"}],
}


def _chat_with_verify(root: Path) -> dict[str, object]:
    return {
        **CHAT,
        "ops": {"verify": {"project_root": str(root), "checks": ["test"]}},
    }


def _project(root: Path) -> None:
    root.mkdir(parents=True, exist_ok=True)
    (root / "ok.py").write_text("print('2 passed in 0.01s')\n", encoding="utf-8")
    profile = detect_project(root)
    profile.commands["test"] = f"{sys.executable} ok.py"
    save_profile(root, profile)


async def test_decisions_endpoint_returns_json_records(client: object, config: AppConfig) -> None:
    from httpx import ASGITransport, AsyncClient

    app = create_app(GatewayState(config))
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as http:
        response = await http.post("/v1/chat/completions", json=CHAT)
        assert response.status_code == 200
        decisions = await http.get("/v1/ops/decisions")
    assert decisions.status_code == 200
    body = decisions.json()
    assert body["count"] == 1
    assert body["decisions"][0]["selected"]["provider"] == "mock"
    assert "reason" in body["decisions"][0]
    path = Path(config.storage.explain_log)
    assert len(path.read_text(encoding="utf-8").splitlines()) == 1


async def test_chat_can_verify_and_escalate_on_failure(config: AppConfig, tmp_path: Path) -> None:
    from httpx import ASGITransport, AsyncClient

    root = tmp_path / "project"
    _project(root)
    config.verifier.allowed_commands = [sys.executable, "python", "pytest", "ruff"]
    state = GatewayState(config)
    state.verifier = Verifier(config.verifier)
    provider = state.registry.get("mock")
    provider.models = provider.models[:2]
    app = create_app(state)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post("/v1/chat/completions", json=_chat_with_verify(root))
    assert response.status_code == 200
    body = response.json()
    assert body["ops"]["verification"]["passed"] is True
    assert response.headers["x-ops-reason"]


def test_explain_log_has_cascade_and_verification_fields(config: AppConfig, tmp_path: Path) -> None:
    from ops.providers.base import ChatMessage, ChatRequest
    from ops.router.cascade import CascadeLevel
    from ops.router.classifier import classify_task
    from ops.router.explain import DecisionLog
    from ops.router.policy import Candidate

    request = ChatRequest(
        model="auto", messages=[ChatMessage(role="user", content="Fix the failing pytest test")]
    )
    classification = classify_task(request)
    candidate = Candidate("mock", "mock/strong", "quality", 2.0)
    entry = DecisionLog(config.storage.explain_log).record(
        request_id="req-1",
        requested_model="auto",
        classification=classification,
        candidates=[candidate],
        selected=candidate,
        reason="chosen",
        cascade=[CascadeLevel.L0.value],
        verification={"passed": True, "failed": 0},
        plain_reason="Chose mock/strong: free and best test pass-rate.",
    )
    raw = Path(config.storage.explain_log).read_text(encoding="utf-8")
    assert "pytest" not in raw
    assert json.loads(raw.strip())["cascade"] == ["L0"]
    assert entry["plain_reason"].startswith("Chose")
