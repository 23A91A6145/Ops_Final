# Metrics sheet

Only measured, reproducible numbers belong here. Anything not measured is `UNKNOWN`.

## Engineering metrics (measured)

| Metric | Value | Source |
|---|---|---|
| Tests passing | 254 | `docs/day11_conclusion.md`, rerun before publishing |
| Lint/format | clean, 279 files | `docs/day11_conclusion.md` |
| Type check | clean, 118 source files | `docs/day11_conclusion.md` |
| Frozen suite | 30 tasks | `eval/tasks/manifest.json` |
| Synthetic matrix | 270 rows | `eval/outcomes/matrix.jsonl` |
| Replay summaries | 44 | `eval/replay/replay.json` |
| Routing overhead p50/p95 | 35.175 / 37.944 ms | `docs/reports/part11_performance.json` |
| Startup | 51.166 ms | `docs/reports/part11_performance.json` |
| Peak RSS | 107.41 MiB | `docs/reports/part11_performance.json` |

Host-specific; not a cross-platform guarantee. Re-run before quoting.

## Product metrics (UNKNOWN)

| Metric | Value |
|---|---|
| External installs | UNKNOWN — 0 confirmed |
| GitHub stars/forks | UNKNOWN |
| Weekly active gateways (opt-in) | UNKNOWN |
| Tasks completed past a limit (real) | UNKNOWN |
| Install-to-first-task time | UNKNOWN — no trial users |
| Day-7 retention | UNKNOWN |
| Issues opened/closed | UNKNOWN |
| Revenue | 0 (none) |

## Evaluation metrics (synthetic)

See `business/dataroom/evaluation.md`. The headline is a **no-win**: Ops 0.700 vs best-single
0.900 at 25 requests/day; ties at 50/100/200. Do not convert this into a traction claim.

## How to update

Re-run the checks and copy exact values, with the date and host. Never estimate a user metric;
record `UNKNOWN` until it is measured.
