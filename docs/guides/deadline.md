# Deadline planner

The planner turns a task, a deadline, and your available quota into a schedule with an ETA and
explicit risk options. All time and cost fields are estimates.

## Plan a task

```bash
ops plan "Fix the failing retry tests" \
  --deadline "2h" \
  --mock \
  --files src/retry.py tests/test_retry.py
```

The response includes `eta_p50`, `eta_p90`, `confidence_label`, `risks`, `options`, and
`is_estimate`. When a deadline cannot be met, Ops returns options instead of silently failing:
wait for a reset, switch to a stronger allowed model, narrow the task, or (with consent) allow
paid capacity.

## Forecast exhaustion

```bash
ops forecast --provider mock --model strong
curl -sS 'http://127.0.0.1:8787/v1/ops/forecast?provider=mock&model=strong'
```

The forecast estimates when request or token quota runs out for a provider/model, so you can
plan around an imminent limit.

## Savings report

```bash
ops report --days 7
curl -sS 'http://127.0.0.1:8787/v1/ops/savings?days=7'
```

Savings compare the chosen path against a counterfactual and are labelled as estimates.

## API contract

The planner API contract and example payloads are in `docs/api/plan.md`. See the
[API reference](api.html) for the full endpoint list.

## Related

- [Free vs paid](free-vs-paid.html) for consent and caps.
- [Routing](routing.html) for model selection.
- [Limitations](limitations.html) for why ETA fields are heuristics.
