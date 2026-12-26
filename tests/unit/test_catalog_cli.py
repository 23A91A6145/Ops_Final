from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from ops.catalog.store import CatalogStore
from ops.cli.main import _close_registry, main
from ops.providers.base import ModelInfo


def test_catalog_store_round_trip(tmp_path: Path) -> None:
    store = CatalogStore(tmp_path / "catalog.db")
    model = ModelInfo(
        id="fake/fixture-model",
        provider="fake",
        tools=True,
        free=True,
        context_window=8192,
        source_url="https://example.test",
    )
    assert store.upsert_many([model]) == 1
    assert store.count() == 1
    assert store.get("fake/fixture-model") is not None
    assert store.list_models("fake")[0].tools is True
    assert store.list_models("other") == []


def test_cli_smoke_uses_mock(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.chdir(tmp_path)
    main(["smoke", "--provider", "mock"])
    payload = json.loads(capsys.readouterr().out)
    assert payload["provider"] == "mock"
    assert payload["model"].startswith("mock/")


def test_close_registry_tolerates_finished_loop() -> None:
    class FinishedLoopRegistry:
        async def aclose(self) -> None:
            raise RuntimeError("Event loop is closed")

    _close_registry(SimpleNamespace(registry=FinishedLoopRegistry()))


def test_cli_hub_bench_and_priors(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.chdir(tmp_path)
    main(["hub", "bench"])
    report = json.loads(capsys.readouterr().out)
    assert report["collector"] == "bench"
    assert report["items_written"] == 4
    main(["hub", "priors"])
    payload = json.loads(capsys.readouterr().out)
    assert payload["formula_version"] == "cred_recency_quality_v1"
    assert any(item["model"] == "mock/strong" for item in payload["priors"])


def test_cli_quota_reports_sourced_limits(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.chdir(tmp_path)
    (tmp_path / "limits.yaml").write_text(
        """limits:
  - provider: mock
    model: "*"
    rpm: UNKNOWN
    rpd: 5
    tpm: UNKNOWN
    tpd: UNKNOWN
    reset_rule: utc_midnight
    reset_timezone: UTC
    source_url: https://example.test
    verified_on: 2026-11-30
    confidence: high
""",
        encoding="utf-8",
    )
    main(["quota"])
    payload = json.loads(capsys.readouterr().out)
    row = payload["quota"][0]
    assert row["provider"] == "mock"
    assert row["reset_rule"] == "utc_midnight"
    assert row["forecasts"][0]["kind"] == "requests"


def test_cli_keys_set_uses_fallback_without_printing_secret(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    def no_keyring(*args: object, **kwargs: object) -> None:
        raise RuntimeError("no keyring")

    monkeypatch.setattr("keyring.set_password", no_keyring)
    monkeypatch.setattr("keyring.get_password", no_keyring)
    monkeypatch.setattr("keyring.delete_password", no_keyring)
    monkeypatch.setenv("OPS_TEST_PROVIDER_KEY", "sk-cli-secret")
    monkeypatch.setenv("OPS_KEYSTORE_PASSWORD", "cli-password")
    config_path = tmp_path / "ops.yaml"
    config_path.write_text(
        f"""version: 1
providers:
  fake:
    enabled: false
    kind: openai
    base_url: https://example.test/v1
    api_key_env: OPS_TEST_PROVIDER_KEY
storage:
  sqlite: {tmp_path / "ops.db"}
  secret_store: {tmp_path / "keys"}
  metadata_file: {tmp_path / "keys" / "keystore.index"}
""",
        encoding="utf-8",
    )
    main(["keys", "set", "fake", "--config", str(config_path)])
    out = capsys.readouterr().out
    assert "sk-cli-secret" not in out
    assert "stored secret for fake" in out
    index = json.loads((tmp_path / "keys" / "keystore.index").read_text())
    assert index == ["fake"]
