# Planner and gate API contract (PART_07)

All endpoints are local gateway endpoints. Every ETA, cost estimate, forecast, and savings number carries `is_estimate: true`.

## `POST /v1/ops/plan`

Request:

```json
{
  "task": "Fix the failing retry tests and verify them",
  "deadline": "2h",
  "task_type": "test_fix",
  "project_root": ".",
  "files": [{"path": "src/retry.py", "size": 4096}],
  "private": false,
  "session_id": "demo-1",
  "allow_paid": false,
  "now": 1764583000.0
}
```

`deadline` accepts a relative duration (`2h`, `45m`, `15s`, `1d`), an ISO-8601 timestamp, or `HH:MM`. `files` is optional; when omitted the planner scans `project_root` non-private files up to the configured step budget.

Response highlights:

```json
{
  "task": "...",
  "now": 1764583000.0,
  "deadline": 1764590200.0,
  "deadline_iso": "...",
  "schedule": [
    {
      "step_id": "step-1",
      "step_type": "test_fix",
      "title": "Fix the failing retry tests",
      "provider": "mock",
      "model": "strong",
      "start": 1764583000.0,
      "finish": 1764583030.0,
      "start_iso": "...",
      "finish_iso": "...",
      "tokens": 7200,
      "cost_usd": 0.0,
      "paid": false,
      "waited_seconds": 0.0,
      "risk": "low",
      "reason": "free model",
      "is_estimate": true
    }
  ],
  "estimates": [
    {
      "id": "step-1",
      "type": "test_fix",
      "title": "Fix the failing retry tests",
      "tokens_p50": 7200,
      "tokens_p90": 11520,
      "seconds_p50": 30.0,
      "seconds_p90": 48.0,
      "risk": "low",
      "basis": "heuristic:test_fix",
      "samples": 0,
      "confidence": "low",
      "is_estimate": true
    }
  ],
  "eta_p50": 1764583170.4,
  "eta_p90": 1764583272.7,
  "eta_p50_iso": "...",
  "eta_p90_iso": "...",
  "confidence": 0.58,
  "confidence_label": "medium",
  "risks": [{"code": "cold_start", "severity": "low", "message": "..."}],
  "needs_paid": false,
  "feasible": true,
  "options": [],
  "is_estimate": true,
  "summary": "estimate: on time; eta p50 170 / p90 273; confidence medium"
}
```

Error codes: `invalid_plan_request` when `task` is empty, `invalid_deadline` when the deadline cannot be parsed.

## UI rendering contract

| UI element | Source field | Required behaviour |
|---|---|---|
| Plan table | `schedule[]` | Show step, model, start/finish ISO, token estimate, cost, paid badge, risk chip, and reason. |
| ETA bar | `eta_p50`, `eta_p90`, `deadline` | Draw p50 marker and p90 band; always show the `estimate` label. |
| Confidence | `confidence`, `confidence_label` | Show the label and numeric value; do not translate to a promise. |
| Risk chips | `risks[]` | Render `severity` and human message. |
| Paid approval | `needs_paid == true` | Ask for consent via `/v1/ops/gate/consent`; never auto-approve in `free_only`. |
| At-risk options | `feasible == false` and `options[]` | Render every option as an actionable button or copyable suggestion. |

## Quota forecast

`GET /v1/ops/forecast?provider=mock&model=strong&now=<epoch>`

```json
{
  "forecasts": [
    {
      "provider": "mock",
      "model": "strong",
      "kind": "requests",
      "remaining": 42.0,
      "exhausts_at": 1764586600.0,
      "confidence": "medium",
      "rate_per_hour": 19.6243,
      "eta_p50": 1764590700.0,
      "eta_p90": 1764594850.0,
      "probability_before_reset": 0.0,
      "cold_start": false,
      "window_seconds": 1980.0,
      "is_estimate": true
    }
  ],
  "now": 1764583000.0,
  "is_estimate": true
}
```

## Cost gate

- `GET /v1/ops/gate` returns `mode`, `daily_cap_usd`, `spent_today_usd`, `remaining_cap_usd`, `consent_ttl_seconds`, `run_active`, and active `consents`.
- `POST /v1/ops/gate/consent` body: `{"session_id": "demo-1", "ttl_seconds": 3600, "cap_usd": 0.0}`. Errors use `invalid_consent` or `consent_refused`.
- `POST /v1/ops/gate/estimate` body: `{"model": "mock/strong", "prompt_tokens": 1000, "completion_tokens": 300, "session_id": "demo-1"}`. Returns `estimate` and `decision` objects. `decision` includes `allowed`, `reason`, `needs_consent`, `mode`, and `remaining_cap_usd`.

## Privacy

`GET /v1/ops/private?path=src/secret.py` returns provider training notes, `allow_feedback_models`, `private_patterns`, `private_model`, and a `path` decision with `private` and `matched`.

## Savings

`GET /v1/ops/savings?days=7&limit=1000` returns the counterfactual savings report: calls, diverted calls/tokens, baseline and actual cost, switches, escalations, estimated time saved, top switch reasons, `baseline_model`, `forecast_accuracy`, `method`, and `is_estimate`.
