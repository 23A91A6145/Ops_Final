# Stall log

Date: 2026-11-30.

## Environment

- OpenCode installed: `1.18.3`
- Ollama installed: `0.32.5`
- Python installed: `3.14.4`
- Target Python: `3.12`
- Keys provided: none
- Live model test executed: no

## Two-model test matrix

| Step | Model A | Model B | Small task | Test command | Result | Notes |
|---|---|---|---|---|---|---|
| 1 | UNKNOWN | UNKNOWN | Add CLI `--version` | `pytest -q` | PENDING | Requires user/account readiness |
| 2 | UNKNOWN | UNKNOWN | Add one adapter docstring test | `pytest -q` | PENDING | Requires user/account readiness |

## Required commands when keys are ready

```bash
opencode --version
opencode /connect
opencode /models
opencode run --model <free-model-a> "Add CLI --version and run pytest -q"
opencode run --model <free-model-b> "Add one adapter docstring test and run pytest -q"
```

## Fields to record per attempt

- Model id and provider
- Start and end time
- Latency and tokens if exposed
- Test command and exit code
- Failure or stall message
- Privacy/feedback flag
- Whether handoff was needed
- Exact explanation shown to user

## Status

Day 1 generation completed the log structure. Two live free-model completions remain blocked because no account/key and no model choices were provided.
