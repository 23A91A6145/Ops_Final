# Day 07 inputs — Deadline planner, forecasting, cost gate, privacy

Generated from `plan/PART_07.md`, the PART_06 handoff, and the offline/mock-only constraint. These are defaults, not user-verified business inputs. Replace them with real work data before using the planner for a live deadline.

## Deadline scenarios

| # | Task | Deadline | Available quota | Notes |
|---:|---|---|---|---|
| 1 | Fix the failing retry tests and verify them | 2 hours | mock provider, 20 requests | comfortable; should stay free |
| 2 | Add upload validation and tests | 45 minutes | mock provider, 8 requests | tight; planner may recommend L0-first or waiting |
| 3 | Investigate a quota regression across providers | 15 minutes | mock provider, 2 requests | intentionally impossible for a full fix; must propose scope cut, local model, wait, or paid consent |

All scenarios assume `free_only` by default and no live provider access in tests.

## Paid cap

- Default daily paid cap: **0**.
- `free_only` remains the default mode.
- An optional small demo cap may be set only for a recorded session with explicit consent.
- The cost gate must refuse silent mode changes mid-run.

## Private projects

Conservative defaults until the user supplies real paths:

- `.env`, `.git/`, `.ssh/`, `.ops/secrets*`, key files, and any path containing `secret`, `private`, or `credential`.
- Private sessions may use only local providers or providers explicitly marked `trains_on_prompts=no`.
- `unknown` and `feedback` policies are treated as unsafe for private work.
- Project-level privacy defaults live in `ops.project.yaml`.

## Provider training notes

| Provider | Trains on prompts | Source | Verified on |
|---|---|---|---|
| mock | no | local fixture | 2026-12-01 |
| ollama | no | local runtime assumption; confirm upstream terms | UNKNOWN |
| zen | unknown | terms not verified in this offline session | UNKNOWN |
| groq | unknown | terms not verified in this offline session | UNKNOWN |
| gemini | unknown | terms not verified in this offline session | UNKNOWN |
| openrouter | unknown | per-model routing terms not verified | UNKNOWN |
| nvidia | unknown | terms not verified in this offline session | UNKNOWN |
| huggingface | unknown | terms not verified in this offline session | UNKNOWN |
| cerebras | unknown | terms not verified in this offline session | UNKNOWN |

Do not mark a provider `no` without a current source URL and verification date.

## Implementation notes for PART_07

- Every ETA and forecast is an estimate; print p50/p90 and confidence, and never hide the word "estimate".
- Impossible deadlines must return options: reduce scope, use a local model, wait for reset, or ask for paid consent.
- Forecasts use exponential smoothing of observed request rate and must label cold-start uncertainty.
- Paid models are never called in `free_only`; the daily cap is enforced across sessions.
- Private sessions never reach `unknown`, `feedback`, or `yes` training endpoints.
- Savings reports compare against a documented single-model counterfactual and mark all estimates.

## Research anchors

- `plan/PART_07.md`
- `plan/OPS_PROMPT_PLAN.md` Appendix A.4
- `docs/research/part05_routing.md`
- `docs/research/part05_verifier_safety.md`
- `AGENTS.md` rules 4, 6, 8, 9, 11, and 12
