from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import pytest

from ops.config import AppConfig
from ops.handoff.checkpoint import CheckpointStore
from ops.handoff.compactor import ContextCompactor
from ops.handoff.toolformat import (
    ToolDefinition,
    ToolFormatError,
    ToolResult,
    calls_to_gemini,
    calls_to_openai,
    calls_to_text,
    definitions_to_gemini,
    definitions_to_openai,
    normalize_calls,
    normalize_definitions,
    normalize_results,
    result_to_gemini,
    result_to_openai,
    text_tool_protocol,
)
from ops.providers.base import ChatMessage, ChatRequest
from ops.providers.mock import MockProvider

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "conversations"


def test_checkpoint_saves_lists_and_verifies_patch(config: AppConfig) -> None:
    store = CheckpointStore(config.storage.sqlite, config.storage.checkpoints)
    first = store.save(
        session_id="s1",
        run_id="r1",
        step_index=0,
        summary="first step",
        state="NEXT",
        todos=["next"],
        files_touched=["app.py"],
        diff="+ print('ok')\n",
        router={"provider": "mock", "model": "mock/strong"},
        verification={"passed": True},
        payload={"task": "demo", "project_root": "."},
    )
    second = store.save(
        session_id="s1",
        run_id="r1",
        step_index=1,
        summary="second step",
        state="NEXT",
    )
    assert first.patch_path is not None
    assert store.patch(first) == "+ print('ok')\n"
    latest = store.latest("s1")
    assert latest is not None and latest.step_index == 1
    assert [item.checkpoint_id for item in store.list("s1")] == [
        second.checkpoint_id,
        first.checkpoint_id,
    ]
    assert store.latest("missing") is None
    assert store.delete("s1") == 2
    assert not Path(first.patch_path).exists()


def test_checkpoint_database_uses_wal(config: AppConfig) -> None:
    CheckpointStore(config.storage.sqlite, config.storage.checkpoints)
    connection = sqlite3.connect(config.storage.sqlite)
    try:
        mode = connection.execute("PRAGMA journal_mode").fetchone()[0]
    finally:
        connection.close()
    assert mode.lower() == "wal"


def test_compaction_reduces_tokens_and_keeps_task_pins_and_next_action() -> None:
    messages = [
        {"role": "system", "content": "system rules"},
        {"role": "user", "content": "TASK: fix retry tests"},
    ]
    for index in range(24):
        content = f"turn {index}: inspected file_{index}.py"
        messages.append({"role": "assistant", "content": content})
        messages.append({"role": "tool", "content": f"FAILED test_{index} ... error"})
        messages.append({"role": "user", "content": f"continue {index}"})
    compactor = ContextCompactor(trigger_tokens=100, keep_last_turns=4, summary_max_chars=2000)
    result = compactor.compact(
        messages,
        task="TASK: fix retry tests",
        pinned=["Do not edit secrets.env"],
        token_budget=500,
        files_touched=["src/retry.py"],
        failing_tests=["test_retry"],
        decisions=["Use the existing retry helper"],
        next_action="run pytest",
    )
    assert result.compacted
    assert result.after_tokens < result.before_tokens
    assert result.dropped_messages > 0
    assert "TASK: fix retry tests" in result.text
    assert "Do not edit secrets.env" in result.text
    assert "run pytest" in result.text
    assert "test_retry" in result.text


async def test_compacted_context_still_completes_with_strong_mock() -> None:
    messages = [{"role": "system", "content": "rules"}]
    for index in range(30):
        messages.append({"role": "user", "content": f"history {index}"})
        messages.append({"role": "assistant", "content": "working"})
    compactor = ContextCompactor(trigger_tokens=10, keep_last_turns=3)
    result = compactor.compact(messages, task="Complete the canned task", token_budget=300)
    provider = MockProvider(provider_id="mock")
    request = ChatRequest(
        model="mock/strong",
        messages=[ChatMessage(**item) for item in result.messages],
    )
    response = await provider.chat(request, "mock/strong")
    assert response.choices[0].message["content"].endswith("pass.")


def test_tool_definitions_round_trip_across_formats() -> None:
    definitions = [
        ToolDefinition(
            name="read_file",
            description="Read a file",
            parameters={"type": "object", "properties": {"path": {"type": "string"}}},
        )
    ]
    openai = definitions_to_openai(definitions)
    gemini = definitions_to_gemini(normalize_definitions(openai))
    back = normalize_definitions(gemini)
    assert back == definitions


def test_tool_fixtures_round_trip_and_malformed_is_rejected() -> None:
    fixtures = sorted(FIXTURES.glob("*.json"))
    assert len(fixtures) == 10
    for path in fixtures:
        fixture = json.loads(path.read_text(encoding="utf-8"))
        shape = fixture["shape"]
        style = "gemini" if shape == "gemini" else "auto"
        if fixture["id"] == "conversation_07":
            with pytest.raises(ToolFormatError):
                normalize_calls(fixture["tool_calls"], style=style)
            continue
        calls = normalize_calls(fixture["tool_calls"], style=style)
        assert calls
        openai = calls_to_openai(calls)
        back_openai = normalize_calls(openai, style="openai")
        gemini = calls_to_gemini(back_openai)
        back_gemini = normalize_calls(gemini, style="gemini")
        text = calls_to_text(back_gemini)
        back_text = normalize_calls(text)
        for original, round_trip in zip(calls, back_text, strict=True):
            assert round_trip.name == original.name
            assert round_trip.arguments == original.arguments
            assert round_trip.id == original.id
        results = normalize_results(fixture["tool_results"])
        if results:
            openai_results = [result_to_openai(item) for item in results]
            assert normalize_results(openai_results, style="openai") == results
            gemini_results = [result_to_gemini(item) for item in results]
            assert normalize_results(gemini_results, style="gemini") == results


def test_text_json_fallback_protocol_and_parsing() -> None:
    definitions = [ToolDefinition("run_tests", "Run tests", {"type": "object"})]
    protocol = text_tool_protocol(definitions)
    assert "run_tests" in protocol
    calls = normalize_calls('{"tool":"run_tests","arguments":{"check":"test"}}')
    assert calls[0].name == "run_tests"
    assert calls[0].arguments == {"check": "test"}
    assert calls[0].id.startswith("call_")
    results = normalize_results(
        ToolResult(call_id=calls[0].id, name="run_tests", content="2 passed")
    )
    assert results[0].content == "2 passed"
