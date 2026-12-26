# Day 5 conclusion — PART_05 router, classifier, cascade, verifier

Ops now chooses models per step from hard constraints, task classification, weighted scores, quota pressure, learned success, and explainable cascade decisions. It verifies test/lint/build outcomes through a sandboxed runner and records every decision for `ops explain` and the decisions API.

## Implemented

- Hard-constraint policy: enabled providers, private/feedback safety, tools, context window after output reserve, free/paid mode, paid consent, user pins, and quota `can_serve`.
- Classifier: keyword/file/tool rules plus deterministic hash-prototype nearest-centroid fallback, top alternatives, confidence, and abstain.
- Scoring: prior, fit, quota, latency, cost, preference, expiry, and exploration terms with all weights in config and per-term explanations.
- Bandit: seeded Thompson sampling with Beta posteriors per task type and model, prior pseudo-counts, persistence, and update on verifier outcome.
- Success predictor: optional deterministic logistic-style model with Platt calibration, Brier/log-loss/ECE metrics, and persistence.
- Cascade: `L0` local/small to `L3` paid, with L0-first step types and escalation reasons.
- Verifier: allow-listed executables, `shell=False`, cwd confinement, environment scrubbing, timeout, output cap, and pytest/jest/ruff/eslint/tsc parsers.
- Explainability: JSONL decision records with dropped candidates, cascade levels, verification, bandit/prediction details, sessions, and switches; no prompt text is stored.
- Gateway: router decisions wired into chat and streaming, `GET /v1/ops/decisions`, `POST /v1/ops/verify`, verification payload in `ops`, and enriched `x-ops-reason`.
- CLI: `ops explain --last|--session|--request` and `ops verify --root --check`.
- Evaluation: seeded offline router simulation, classifier fixture, smoke report, and notebook.

## Acceptance

| Requirement | Result |
|---|---|
| Bandit beats round-robin and fixed-order fallback on tasks-per-quota | 0.7989 vs 0.6022 and 0.5944; seed 7, 900 tasks |
| Classifier accuracy reported on 20 prompts | 20/20, 100%, no misclassifications |
| Verifier handles pass, fail, timeout, missing tool, giant output | covered by unit tests |
| Every routed request has a stored decision and readable explanation | covered by gateway and CLI tests |
| OpenCode through `ops/auto` shows different models used for different steps | blocked: offline/mock-only scope and no live OpenCode session |

## Evaluation

- Classifier fixture: `tests/fixtures/part05_labelled_prompts.json`.
- Router report: `eval/notebooks/part05_router.md`.
- Raw reports: `.ops/eval/router_7.json` and `.ops/eval/smoke_7.json`.
- Smoke command: `python -m ops.eval.run --suite smoke --mock`.
- Router command: `python -m ops.eval.run --suite router --mock --tasks 900 --seed 7`.

## Verification

- `pytest -q`: 113 passed.
- `ruff check .`: all checks passed.
- `ruff format --check .`: all files formatted.
- `mypy src/ops`: success, no issues in 86 source files.
- `pre-commit run --all-files`: all configured hooks passed with the activated virtual environment.
- Smoke verify: `ops verify --root fixtures/projects/python_lib --check test` returns `passed=true`.
- Smoke eval: `python -m ops.eval.run --suite smoke --mock` returns `status=pass`.

## Risks and deferred work

- Mock success rates are fixed; real provider outcomes require later validation.
- The optional logistic predictor is implemented but the router primarily relies on the bandit for learned fit.
- Paid `L3` remains unreachable until the full cost gate and explicit consent land in PART_07.
- Privacy filtering is conservative and partial until the complete privacy gate in PART_07.
- Live provider validation, OpenCode dogfooding, and the two-model stall test remain blocked by offline/mock-only scope.
- No account-specific limits were supplied, so quota and expiry logic are exercised with seeded fixtures.

## Next handoff

PART_06 needs `inputs/day06_inputs.md` with ten sanitised real agent conversations and tool calls for handoff tests. Under the current offline-only choice, synthetic fixtures are required until real captured conversations are provided.

## Suggested commit message

`feat: implement explainable router cascade and sandboxed verifier`
