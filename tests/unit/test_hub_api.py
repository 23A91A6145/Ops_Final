from __future__ import annotations

import sqlite3
from contextlib import closing
from pathlib import Path

import pytest
from httpx import AsyncClient

from ops.gateway.state import GatewayState
from ops.hub.ingest.base import now_iso
from ops.hub.service import HubService

PASSWORD = "correct horse battery staple"
OWNER_EMAIL = "owner@example.com"
VIEWER_EMAIL = "viewer@example.com"


async def _signup_owner(client: AsyncClient) -> str:
    response = await client.post(
        "/v1/ops/auth/signup",
        json={"email": OWNER_EMAIL, "password": PASSWORD},
    )
    assert response.status_code == 200, response.text
    return str(response.json()["csrf"])


@pytest.mark.asyncio
async def test_hub_endpoints_require_auth(client: AsyncClient, state: GatewayState) -> None:
    await _signup_owner(client)
    client.cookies.clear()
    for path in (
        "/v1/ops/hub/sources",
        "/v1/ops/hub/stale",
        "/v1/ops/hub/provenance/mock/strong",
        "/v1/ops/hub/runs",
    ):
        response = await client.get(path)
        assert response.status_code == 401, f"{path}: {response.status_code} {response.text}"


@pytest.mark.asyncio
async def test_hub_endpoints_allow_viewer_read_only_with_global_scope(
    client: AsyncClient, state: GatewayState
) -> None:
    csrf = await _signup_owner(client)
    HubService(state.config, state=state).run_all()
    created = await client.post(
        "/v1/ops/auth/members",
        headers={"x-ops-csrf": csrf},
        json={"email": VIEWER_EMAIL, "password": PASSWORD, "role": "viewer"},
    )
    assert created.status_code == 200, created.text
    await client.post("/v1/ops/auth/logout", headers={"x-ops-csrf": csrf})
    login = await client.post(
        "/v1/ops/auth/login",
        json={"email": VIEWER_EMAIL, "password": PASSWORD},
    )
    assert login.status_code == 200, login.text

    sources = await client.get("/v1/ops/hub/sources")
    assert sources.status_code == 200, sources.text
    body = sources.json()
    assert body["scope"] == "global_catalog"
    assert body["total"] >= 1
    assert len(body["items"]) == body["total"]
    assert "source_id" in body["items"][0]
    assert "trust_level" in body["items"][0]
    assert str(state.config.storage.data_hub) not in sources.text

    runs = await client.get("/v1/ops/hub/runs")
    assert runs.status_code == 200, runs.text
    assert runs.json()["scope"] == "global_catalog"
    assert runs.json()["total"] >= 5
    first_run = runs.json()["items"][0]
    assert first_run["collector"] in {"catalog", "limits", "price", "bench", "news"}
    assert "T" in first_run["started_at"]


@pytest.mark.asyncio
async def test_hub_pagination_stale_provenance_and_no_writes(
    client: AsyncClient, state: GatewayState
) -> None:
    await _signup_owner(client)
    service = HubService(state.config, state=state)
    service.run_all()
    snap = service.store.insert_snapshot(
        "manual-curated",
        b"stale-fixture",
        parser="test.v1",
        parser_version="0.1.0",
        captured_at=now_iso(),
    )
    service.store.insert_datum(
        snap,
        kind="price",
        subject="mock/old",
        key="input_price_usd",
        value=0.0,
        observed_at="2020-01-01",
    )

    def _counts() -> tuple[int, int, int]:
        with closing(sqlite3.connect(Path(state.config.storage.data_hub))) as conn:
            s = conn.execute("SELECT COUNT(*) FROM sources").fetchone()[0]
            d = conn.execute("SELECT COUNT(*) FROM datums").fetchone()[0]
            r = conn.execute("SELECT COUNT(*) FROM ingestion_runs").fetchone()[0]
        return (int(s), int(d), int(r))

    before = _counts()

    page = await client.get("/v1/ops/hub/sources", params={"limit": 1, "offset": 1})
    assert page.status_code == 200, page.text
    assert len(page.json()["items"]) == 1
    assert page.json()["limit"] == 1
    assert page.json()["offset"] == 1
    assert page.json()["total"] >= 2

    stale = await client.get("/v1/ops/hub/stale", params={"limit": 10, "offset": 0})
    assert stale.status_code == 200, stale.text
    stale_body = stale.json()
    assert stale_body["scope"] == "global_catalog"
    assert stale_body["thresholds"]["price"] == 7
    assert any(
        item["subject"] == "mock/old" and item["age_days"] > 7 for item in stale_body["items"]
    )

    provenance = await client.get(
        "/v1/ops/hub/provenance/mock/strong", params={"limit": 2, "offset": 0}
    )
    assert provenance.status_code == 200, provenance.text
    prov_body = provenance.json()
    assert prov_body["scope"] == "global_catalog"
    assert prov_body["model"] == "mock/strong"
    assert prov_body["total"] >= 2
    assert len(prov_body["items"]) == 2
    assert prov_body["items"][0]["provenance"].get("source_url")

    missing = await client.get("/v1/ops/hub/provenance/does-not-exist/model")
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "not_found"

    assert _counts() == before


@pytest.mark.asyncio
async def test_hub_empty_dataset_and_malformed_datum_value(
    client: AsyncClient, state: GatewayState
) -> None:
    await _signup_owner(client)
    for path in ("/v1/ops/hub/sources", "/v1/ops/hub/stale", "/v1/ops/hub/runs"):
        resp = await client.get(path)
        assert resp.status_code == 200, resp.text
        assert resp.json()["items"] == []
        assert resp.json()["total"] == 0

    snap = state.data_hub.insert_snapshot(
        "manual-curated",
        b"bad-json",
        parser="test.v1",
        parser_version="0.1.0",
        captured_at=now_iso(),
    )
    with closing(sqlite3.connect(Path(state.config.storage.data_hub))) as conn:
        conn.execute(
            "INSERT INTO datums(datum_id, snapshot_id, kind, subject, key, value, "
            "observed_at, quality, provenance) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                "datum-bad",
                snap,
                "benchmark",
                "mock/bad",
                "score",
                "{oops",
                "2026-12-20",
                0.5,
                "{bad",
            ),
        )
        conn.commit()

    resp = await client.get("/v1/ops/hub/provenance/mock/bad")
    assert resp.status_code == 200, resp.text
    item = resp.json()["items"][0]
    assert item["value"] == "{oops"
    assert item["provenance"] == {}
