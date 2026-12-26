# PART_07 exhaustion forecast and calibration research

Date: 2026-12-01. Scope: request-rate smoothing, exhaustion ETA, backtesting, and success calibration. Offline/mock-only.

## Verified sources

| Source | URL | Use |
|---|---|---|
| Python `math.exp` | https://docs.python.org/3.12/library/math.html#math.exp | Poisson CDF term. |
| NumPy exponential moving average concepts | https://numpy.org/doc/stable/reference/generated/numpy.convolve.html | EWMA reference; implementation uses stdlib only. |
| scikit-learn calibration | https://scikit-learn.org/stable/modules/calibration.html | Platt/isotonic background. |
| scikit-learn Brier score | https://scikit-learn.org/stable/modules/model_evaluation.html#scoring-parameter | Score choice for success predictions. |
| OpenRouter limits | https://openrouter.ai/docs/api/reference/limits | RPD/RPM semantics used in forecast fields. |
| Gemini limits | https://ai.google.dev/gemini-api/docs/rate-limits | Reset-time semantics. |

Local anchors: `src/ops/quota/forecast.py`; `eval/analysis/calibration.py`; `tests/unit/test_part07_forecast.py`; `tests/unit/test_part07_report.py`.

## Rate model

Usage arrives as `UsageSample(timestamp, requests)`. Ops sorts samples, computes each inter-arrival rate as `requests / (delta / 3600)`, and smooths:

`rate = alpha * observed + (1 - alpha) * previous_rate`

The prior is `forecast.prior_rate_per_hour`, default `1.0`. Cold start is true when there are fewer than `min_samples` samples or no usable interval. Cold-start forecasts are labelled `confidence: low` and `cold_start: true`.

## Exhaustion estimate

For a known daily limit and used count:

- `remaining = max(0, limit - used)`
- `eta_p50 = now + remaining / rate * 3600`
- `eta_p90 = now + remaining / (rate * p90_rate_factor) * 3600`, with `p90_rate_factor < 1`
- `P(exhaust before reset) = 1 - PoissonCDF(needed - 1, mean)`, where `mean = rate * seconds_to_reset / 3600` and `needed = ceil(remaining)`

`Forecast.as_dict()` always includes `is_estimate=True`. Missing limits are omitted, not zero-filled.

## Backtest

`backtest_series` replays one exhaustion trace and returns:

- `samples`: number of pre-exhaustion prediction points.
- `mae_seconds`: mean absolute error of predicted time-to-exhaustion.
- `calibration_error`: weighted absolute residual by bucket.
- `bins`: bucket count and mean residual.
- `cold_start_fraction`: share of predictions made during cold start.

This is a small, auditable backtest. It assumes the trace contains a single exhaustion event and uses request counts for both rate and exhaustion; token forecasts are only as good as the request-to-token proxy.

## Success calibration

`eval/analysis/calibration.py` computes Brier score and expected calibration error (ECE) over ten reliability bins before and after a fitted Platt scaling. It writes `calibration_<name>.csv`, `.png`, and `.json`.

Isotonic regression was researched but not implemented in this part; Platt scaling was selected for the offline standard-library implementation. Real accuracy needs sanitised production outcomes.

## Honesty rules

- Every plot and report must say the data are estimates and identify the sample size.
- Never present a cold-start forecast as high confidence.
- Missing or stale provider limits remain `UNKNOWN`; do not infer a limit from one observation.
- Do not use reported savings or calibration as billing truth.
