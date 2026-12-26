from __future__ import annotations

from pathlib import Path

import pytest

from ops.config import ConfigError, default_config, load_config, merge_config


def test_default_config_enables_mock_only() -> None:
    config = default_config(mock=True)
    assert config.enabled_providers() == ["mock"]
    assert config.server.host == "127.0.0.1"
    assert config.server.port == 8787
    assert config.mode.free_only is True


def test_load_config(tmp_path: object) -> None:
    path = tmp_path / "ops.yaml"
    path.write_text(
        """version: 1
server:
  host: 127.0.0.1
  port: 9999
providers:
  groq:
    enabled: true
    kind: openai
    base_url: https://api.groq.com/openai/v1
    api_key_env: GROQ_API_KEY
""",
        encoding="utf-8",
    )
    config = load_config(path)
    assert config.server.port == 9999
    assert config.enabled_providers() == ["groq"]


def test_load_config_rejects_invalid_version(tmp_path: object) -> None:
    path = tmp_path / "bad.yaml"
    path.write_text("version: 9\n", encoding="utf-8")
    with pytest.raises(ConfigError):
        load_config(path)


def test_load_config_missing_file_is_actionable(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    with pytest.raises(ConfigError) as excinfo:
        load_config("ops.yaml")
    message = str(excinfo.value)
    assert "config file not found: ops.yaml" in message
    assert str(tmp_path) in message
    assert "repository root" in message
    assert "--mock" in message


def test_merge_config_adds_mock_to_custom_config(tmp_path: object) -> None:
    path = tmp_path / "ops.yaml"
    path.write_text(
        """version: 1
providers:
  groq:
    enabled: false
    kind: openai
    base_url: https://api.groq.com/openai/v1
    api_key_env: GROQ_API_KEY
""",
        encoding="utf-8",
    )
    config = merge_config(load_config(path), {"providers": {"mock": {"enabled": True}}})
    assert config.providers["mock"].kind == "mock"
    assert config.providers["mock"].enabled is True
    assert "mock" in config.enabled_providers()


def test_merge_config_keeps_known_provider_defaults(tmp_path: object) -> None:
    path = tmp_path / "ops.yaml"
    path.write_text("version: 1\nproviders: {}\n", encoding="utf-8")
    config = merge_config(load_config(path), {"providers": {"groq": {"enabled": True}}})
    assert config.providers["groq"].base_url == "https://api.groq.com/openai/v1"
    assert config.providers["groq"].api_key_env == "GROQ_API_KEY"
