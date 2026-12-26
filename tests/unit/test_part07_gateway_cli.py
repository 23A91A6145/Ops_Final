from __future__ import annotations

import json
import time

from ops.cli.main import main


async def test_plan_endpoint_returns_eta_and_confidence(client) -> None:  # type: ignore[no-untyped-def]
    response = await client.post(
        "/v1/ops/plan",
        json={"task": "fix the failing retry tests", "deadline": "2h"},
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["is_estimate"] is True
    assert payload["schedule"]
    assert payload["eta_p50"] <= payload["eta_p90"]
    assert payload["confidence_label"] in {"high", "medium", "low"}
    assert payload["feasible"] is True


async def test_plan_endpoint_impossible_deadline_offers_options(client) -> None:  # type: ignore[no-untyped-def]
    response = await client.post(
        "/v1/ops/plan",
        json={"task": "investigate a quota regression", "deadline": "1s"},
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["feasible"] is False
    assert len(payload["options"]) == 4


async def test_plan_endpoint_rejects_bad_deadline(client) -> None:  # type: ignore[no-untyped-def]
    response = await client.post(
        "/v1/ops/plan", json={"task": "fix the tests", "deadline": "tomorrow"}
    )
    assert response.status_code == 400


async def test_plan_endpoint_accepts_epoch_deadline(client) -> None:  # type: ignore[no-untyped-def]
    deadline = int(time.time()) + 3600
    response = await client.post(
        "/v1/ops/plan",
        json={"task": "fix the failing retry tests", "deadline": deadline},
    )
    assert response.status_code == 200
    payload = response.json()
    assert abs(payload["deadline"] - deadline) < 1.0
    assert payload["feasible"] is True


async def test_plan_endpoint_accepts_millisecond_deadline(client) -> None:  # type: ignore[no-untyped-def]
    deadline_ms = int(time.time() * 1000) + 3_600_000
    response = await client.post(
        "/v1/ops/plan",
        json={"task": "fix the failing retry tests", "deadline": deadline_ms},
    )
    assert response.status_code == 200
    assert abs(response.json()["deadline"] - deadline_ms / 1000) < 1.0


async def test_forecast_endpoint_returns_estimates(client) -> None:  # type: ignore[no-untyped-def]
    response = await client.get("/v1/ops/forecast")
    assert response.status_code == 200
    payload = response.json()
    assert payload["is_estimate"] is True
    assert isinstance(payload["forecasts"], list)


async def test_gate_endpoints_enforce_free_only(client) -> None:  # type: ignore[no-untyped-def]
    status = await client.get("/v1/ops/gate")
    assert status.status_code == 200
    assert status.json()["mode"] == "free_only"
    assert status.json()["daily_cap_usd"] == 0.0
    consent = await client.post("/v1/ops/gate/consent", json={"session_id": "s1"})
    assert consent.status_code == 400


async def test_private_endpoint_describes_policy(client) -> None:  # type: ignore[no-untyped-def]
    response = await client.get("/v1/ops/private?path=.env")
    assert response.status_code == 200
    payload = response.json()
    assert payload["private_model"] == "ops/private is local only"
    assert payload["path"]["private"] is True


async def test_savings_endpoint_is_estimate(client) -> None:  # type: ignore[no-untyped-def]
    response = await client.get("/v1/ops/savings?days=7")
    assert response.status_code == 200
    assert response.json()["is_estimate"] is True
    assert response.json()["calls"] == 0


def test_cli_plan_forecast_private_report_and_gate(capsys) -> None:  # type: ignore[no-untyped-def]
    main(["plan", "fix the failing retry tests", "--deadline", "2h", "--mock"])
    plan = json.loads(capsys.readouterr().out)
    assert plan["schedule"] and plan["eta_p50"] <= plan["eta_p90"]

    main(["plan", "investigate a quota regression", "--deadline", "1s", "--mock"])
    impossible = json.loads(capsys.readouterr().out)
    assert impossible["feasible"] is False

    main(["forecast"])
    assert "forecasts" in json.loads(capsys.readouterr().out)

    main(["private", "--path", ".env"])
    assert json.loads(capsys.readouterr().out)["path"]["private"] is True

    main(["report", "--days", "7"])
    assert json.loads(capsys.readouterr().out)["is_estimate"] is True

    main(["gate", "status"])
    assert json.loads(capsys.readouterr().out)["mode"] == "free_only"
