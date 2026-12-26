# PART_07 deadline and forecast evaluation notebook

Offline/mock-only evaluation for PART_07 step estimation, scheduling, exhaustion forecasting, calibration, cost gate, privacy, and savings reporting. No live provider calls, network, or API keys were used.

## Unit tests

Command:

```bash
.venv/bin/python -m pytest -o addopts= -q \
  tests/unit/test_part07_planner.py \
  tests/unit/test_part07_forecast.py \
  tests/unit/test_part07_gate.py \
  tests/unit/test_part07_report.py \
  tests/unit/test_part07_gateway_cli.py
```

Result: **41 passed in 1.45s**.

Full suite: `184 passed in 6.97s`.

## Deadline scenarios

Source: `inputs/day07_inputs.md`. The scenarios were replayed with a `mock/strong` capacity of `free=True`, `trains_on_prompts=no`, `local=False`, `reset_at=now + 3600`, and a `PlanPolicy(free_only=True, private=False)`.

| # | Task | Deadline | Quota | Steps | Feasible | ETA p50 | ETA p90 | Confidence | Risks / options |
|---:|---|---:|---:|---:|---|---:|---:|---|---|
| 1 | Fix the failing retry tests and verify them | 2h | 20 requests | 3 | yes | 170.4s | 272.7s | 0.58 medium | `cold_start` |
| 2 | Add upload validation and tests | 45m | 8 requests | 3 | yes | 188.9s | 302.2s | 0.58 medium | `cold_start` |
| 3 | Investigate a quota regression across providers | 15m | 2 requests | 4 | no | 3719.2s | 3867.2s | 0.06 low | `deadline_missed`, `waiting_for_reset`, `cold_start`; four options returned |

Interpretation: comfortable and tight scenarios stay free and on time. The impossible scenario waits for reset, misses the deadline, and exposes all four remediation options instead of silently proceeding.

## Replanning check

`tests/unit/test_part07_planner.py` replays a completed step with actual duration above `drift_threshold * p50`. The new plan widens remaining `p90` estimates, adjusts simulated quota and spend, and adds an `estimate_drift` risk. This validates the A.4 re-plan loop without calling a provider.

## Exhaustion forecast

Fixture: 12 usage samples spaced 180 seconds apart, one request per sample.

```python
from ops.quota.forecast import UsageSample, backtest_series

samples = [UsageSample(now + i * 180, 1) for i in range(12)]
report = backtest_series(samples, limit=8, alpha=0.3, min_samples=3)
```

Result: `samples=4`, `mae_seconds=149.66`, `calibration_error=0.0`, one probability bucket, `cold_start_fraction=0.0`.

With `requests_used=8`, `rpd=50`, `tpd=100000`, and `next_reset=now + 3600`, the request forecast produced `rate_per_hour=19.6243`, `remaining=42`, `eta_p50` about 2.05 hours out, `eta_p90` about 3.51 hours out, `probability_before_reset=0.0`, `confidence=medium`, `cold_start=false`.

Limitation: token forecasts use the same request-rate proxy, so token ETA is directional until token-specific smoothing is added.

## Success calibration

Fixture: 60 deterministic synthetic `SuccessRecord` rows across `tests`, `debug`, and `refactor`, with `mock/weak` and `mock/strong`.

```bash
PYTHONPATH=src:eval .venv/bin/python - <<'PY'
import json
from analysis.calibration import analyse
from ops.router.predict import SuccessRecord
records = []
for i in range(60):
    task_type = "tests" if i % 3 == 0 else "debug" if i % 3 == 1 else "refactor"
    model = "mock/weak" if i % 4 == 0 else "mock/strong"
    records.append(SuccessRecord(
        task_type=task_type,
        model=model,
        context_tokens=2000 + i * 37,
        step_index=i % 6,
        escalation_level=i % 3,
        success=(i % 5 != 0),
    ))
print(json.dumps(analyse(records).as_dict(), indent=2))
PY
```

Result: Brier `0.171097 -> 0.166984`; ECE `0.083062 -> 0.063747`; fitted Platt slope `0.5`, bias `0.4`. `save_report()` writes CSV, PNG, and JSON to `.ops/eval` (or `--out`).

Isotonic regression is documented in research but not implemented in this offline script.

## Gates and reports

- Free-only tests verify paid estimates are denied and consent cannot be granted.
- Ask-before-paid tests verify consent is required and expires by TTL.
- Daily cap tests verify spend persists across gate instances and sessions.
- Mid-run mode changes raise `ModeChangeError`.
- Private routing tests drop remote providers whose training policy is `unknown` or `feedback`.
- Savings report tests verify counterfactual pricing, switch reasons, escalation count, and `is_estimate=True`.

## Reproduce everything

```bash
PATH="$PWD/.venv/bin:$PATH" pytest -q
PATH="$PWD/.venv/bin:$PATH" ruff check .
PATH="$PWD/.venv/bin:$PATH" ruff format --check .
PATH="$PWD/.venv/bin:$PATH" mypy src/ops
PATH="$PWD/.venv/bin:$PATH" pre-commit run --all-files
```
