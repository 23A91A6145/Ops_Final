# Day 05 inputs — Router, classifier, cascade, verifier

Generated from `plan/PART_05.md`, `plan/OPS_PROMPT_PLAN.md` Appendix A.2/A.3/A.6, the PART_04 handoff, and offline/mock constraints. No live provider calls were made.

## Frozen labelled prompt set

Source fixture: `tests/fixtures/part05_labelled_prompts.json`. Labels use the PART_05 task taxonomy, with `test_fix` retained as a compatibility alias for the existing PART_03 prior key.

| # | Prompt | Label |
|---:|---|---|
| 1 | Fix the failing pytest test in test_quota.py | test_fix |
| 2 | Add unit tests for the quota tracker and fake clocks | tests |
| 3 | Debug the traceback from the gateway route | debug |
| 4 | Refactor the provider registry to remove duplicate lookups | refactor |
| 5 | Scaffold a boilerplate CLI command for the new report | boilerplate |
| 6 | Update the README and docs for the upload API | docs |
| 7 | Design the architecture for offline model routing | architecture |
| 8 | Build a React button component with accessibility states | ui |
| 9 | Add a GitHub Actions workflow for lint and tests | devops |
| 10 | Parse the CSV dataset and repair missing values | data |
| 11 | Investigate the null pointer error in the request parser | debug |
| 12 | Simplify the context builder by extracting helpers | refactor |
| 13 | Generate a stub module and a minimal package layout | boilerplate |
| 14 | Write documentation for the decision log schema | docs |
| 15 | Create an ADR for the cascade escalation policy | architecture |
| 16 | Style the settings page layout with CSS grid | ui |
| 17 | Containerize the gateway with Docker and set up deploy | devops |
| 18 | Run a SQL query against SQLite and export JSON | data |
| 19 | Cover the verifier timeout path with pytest | tests |
| 20 | Reproduce the crash from the stack trace in the worker | debug |

## Routing preferences

- Free-only and local-only hard constraints stay on for all default and mock runs.
- Boilerplate, tests/docs, rename, and format-like steps enter L0 first.
- Debug and architecture steps may start at L1 if classifier confidence is high.
- Paid L3 is unreachable unless the complete cost gate and explicit consent exist; both are deferred to PART_07.
- Private sessions require local providers or models with no feedback/training use.
- Tool requests require `tools=true`; context overflow is a hard drop after reserving output tokens.
- Pinned models still pass every hard constraint; pinning never bypasses safety.

## Starting weights

| Term | Weight |
|---|---:|
| prior | 0.20 |
| fit | 0.30 |
| quota pressure | 0.20 |
| latency | 0.10 |
| cost | 0.10 |
| preference | 0.10 |
| expiry urgency | 0.15 |
| exploration | 0.10 |

Bandit cold start: `alpha = 1 + prior_strength × benchmark_prior`, `beta = 1 + prior_strength × (1 - benchmark_prior)`, with `prior_strength=10` as the configurable starting value. Classifier rule confidence starts at `0.65` with a `0.15` tool bonus; embedding margin confidence uses `tau=0.2`; minimum confidence is `0.35`.

## Verifier commands for sample projects

- `fixtures/projects/python_lib`: `python -m pytest -q`, `ruff check .`.
- `fixtures/projects/js_web_app`: `npm test`, `npm run lint`.
- `fixtures/projects/docs_heavy`: no executable checks; verification is not applicable.
- Unit tests use a temporary project with a Python script and an absolute interpreter path from `sys.executable`; no network or package installation.

## Research anchors

- `docs/research/part05_routing.md`
- `docs/research/part05_verifier_safety.md`
- `plan/OPS_PROMPT_PLAN.md:1284-1314`
- `plan/OPS_PROMPT_PLAN.md:652-665`
- `AGENTS.md` rules 4, 5, 6, 8, 9, 11, and 12

## Results snapshot

Results are written after the seeded evaluation run and recorded in `docs/day05_conclusion.md` and `eval/notebooks/part05_router.md`.
