from __future__ import annotations

from pathlib import Path

import pytest

from ops.secrets.store import SecretStore


def _no_keyring(*args: object, **kwargs: object) -> None:
    raise RuntimeError("no keyring")


def test_encrypted_fallback_round_trip(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("keyring.set_password", _no_keyring)
    monkeypatch.setattr("keyring.get_password", _no_keyring)
    monkeypatch.setattr("keyring.delete_password", _no_keyring)
    store = SecretStore(tmp_path / "secrets", password="test-password")
    store.set("groq", "sk-secret-value")
    assert store.get("groq") == "sk-secret-value"
    assert store.list_providers() == ["groq"]
    assert "sk-secret-value" not in store.file_path.read_text(encoding="utf-8")
    assert "sk-secret-value" not in store.index_path.read_text(encoding="utf-8")
    assert store.delete("groq") is True
    assert store.get("groq") is None


def test_env_secret_takes_priority(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OPS_TEST_SECRET", "env-secret")
    store = SecretStore(tmp_path / "secrets", password="test-password")
    assert store.get("anything", "OPS_TEST_SECRET") == "env-secret"
