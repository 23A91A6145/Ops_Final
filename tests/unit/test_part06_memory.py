from __future__ import annotations

import stat

from ops.agents.base import Permission
from ops.memory.files import MemoryAgent, MemoryStore, redact_secrets


def test_memory_writes_atomic_files_and_redacts_secrets(tmp_path: object) -> None:
    store = MemoryStore(str(tmp_path), max_file_chars=1000)
    store.write_snapshot(
        "session-1",
        task="Fix the retry flow",
        steps=[{"id": "step-1", "title": "Inspect", "type": "inspect"}],
        facts=["api_key=supersecret123", "Use pytest"],
        decisions=["Keep the existing public API"],
        quota={"mock": "10 remaining"},
    )
    files = store.show("session-1")
    assert set(files) == {"PLAN.md", "MEMORY.md", "DECISIONS.md", "QUOTA.md"}
    assert "- [ ] Inspect (inspect)" in files["PLAN.md"]
    assert "supersecret123" not in files["MEMORY.md"]
    assert "[REDACTED]" in files["MEMORY.md"]
    assert "Keep the existing public API" in files["DECISIONS.md"]
    assert "mock: 10 remaining" in files["QUOTA.md"]
    path = store.path("session-1", "MEMORY.md")
    mode = stat.S_IMODE(path.stat().st_mode)
    assert mode == 0o600


def test_memory_caps_size_and_compacts_duplicates(tmp_path: object) -> None:
    store = MemoryStore(str(tmp_path), max_file_chars=120)
    store.write("session-2", "MEMORY.md", "same\nsame\nsame\n" + "x" * 500)
    text = store.read("session-2", "MEMORY.md")
    assert len(text) <= 120
    store.write("session-3", "MEMORY.md", "fact\nfact\n")
    report = store.compact("session-3")
    assert report.saved_chars >= 0
    assert store.read("session-3", "MEMORY.md").count("fact") == 1


def test_redact_secrets_supports_common_tokens() -> None:
    text = "key=sk-abcdefgh123 password=hunter2 ghp_abcdefghijklmnopqrst Bearer abc.def"
    redacted = redact_secrets(text)
    assert "sk-abcdefgh123" not in redacted
    assert "hunter2" not in redacted
    assert "ghp_abcdefghijklmnopqrst" not in redacted
    assert "abc.def" not in redacted


async def test_memory_agent_updates_files(tmp_path: object) -> None:
    from ops.agents.base import (
        AgentBudget,
        AgentContext,
        CancellationToken,
    )

    store = MemoryStore(str(tmp_path), max_file_chars=2000)
    agent = MemoryAgent(store)
    ctx = AgentContext(
        session_id="session-agent",
        task="Document retry",
        project_root=tmp_path,  # type: ignore[arg-type]
        permissions=agent.permissions,
        budget=AgentBudget(100, 5.0, 0),
        cancellation=CancellationToken(),
        metadata={"steps": [{"id": "s1", "title": "Write docs", "type": "docs"}]},
    )
    result = await agent.run(ctx)
    assert result.success
    assert "Write docs" in store.read("session-agent", "PLAN.md")


def test_memory_rejects_unknown_file_and_unsafe_session(tmp_path: object) -> None:
    store = MemoryStore(str(tmp_path))
    try:
        store.write("session", "../escape", "nope")
        raise AssertionError("expected ValueError")
    except ValueError:
        pass
    path = store.write("../bad", "PLAN.md", "safe")
    assert store.root in path.parents
    assert Permission.WRITE_FILES.value == "write_files"
