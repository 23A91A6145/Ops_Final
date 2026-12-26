# Demo video script (2–3 minutes)

Not recorded yet. This script keeps the demo honest: it shows the forced-limit flow and the real
diagnostics, not a fabricated benchmark win.

## Setup before recording

```bash
python3 -m venv .venv && . .venv/bin/activate
python -m pip install -e ".[dev]"
ops start --mock
ops status
```

Use a clean terminal, large font, and a timer. Add captions for every spoken line. Never show
real keys, tokens, or personal paths.

## 0:00–0:10 — Problem

Caption: "Your agent stops when a free limit runs out."
Show a terminal where a request fails with a limit error. Say: users wait or reconfigure by
hand, and lose context.

## 0:10–0:40 — Add a task and deadline

```bash
ops init --root .
ops plan "Fix the failing retry tests" --deadline "2h" --mock \
  --files src/retry.py tests/test_retry.py
```

Caption: "Ops plans against the deadline and remaining quota." Point at `eta_p50`, `eta_p90`,
and `is_estimate`.

## 0:40–1:40 — Forced limit → automatic switch → resume → tests pass

```bash
ops agent demo --mock
```

Caption each beat: provider A fails at its limit; Ops switches; it resumes from a checkpoint;
verification passes. Show `ops explain --last` and the `x-ops-reason` field.

## 1:40–2:10 — Results table and savings (honest)

Show `docs/reports/part11.md`. Say clearly:
"The evaluation is synthetic and shows no win over a strong single model. I'm showing it because
the harness is reproducible, not because it proves a gain."

Show `ops report --days 7` and note that savings are estimates.

## 2:10–2:30 — Install in three commands

```bash
python3 -m venv .venv && . .venv/bin/activate
python -m pip install -e ".[dev]"
ops start --mock
```

Caption: "Open http://127.0.0.1:8787/app/ and point your agent at /v1 with model auto."

## 2:30–2:40 — Close

Caption: "Ops: never stall at a free limit. MIT licensed. Works with OpenCode, Cline, Continue,
and Aider." Add the repository URL.

## Editing checklist

- [ ] Captions on; no secrets or personal data on screen.
- [ ] The no-win result is stated, not hidden.
- [ ] Every command shown exists in this repo.
- [ ] Video length 2–3 minutes.
- [ ] Upload only after owner approval.
