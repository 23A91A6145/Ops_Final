# Day 6 conclusion — PART_06 agents, checkpoint, and handoff

Ops can now run a multi-step task as cooperating agents, checkpoint every step, resume after a forced stop, compact long histories, and carry tool calls and results across OpenAI, Gemini, and text-JSON shapes. Every agent has an explicit permission set and a token/second/retry budget; model output is treated as untrusted until the orchestrator authorises a tool.

## Implemented

- Agent protocol and runtime: `agents/base.py` defines permissions, per-agent budgets, cancellation, events, `AgentResult`, and `checked_model_call` with retry and timeout accounting.
- Orchestrator: `agents/orchestrator.py` implements `INTAKE -> PLAN -> STEP_LOOP -> VERIFY -> ESCALATE|NEXT -> DONE|BLOCKED`, event emission, checkpointing after each step, budget enforcement, cancellation, and resume.
- Planner: validated step JSON with type, size estimate, duration, and risk; deterministic heuristic fallback when the model returns invalid JSON or errors.
- Reviewer: static diff rules plus a reviewer model from a different provider for risky changes; high severity or provider mismatch blocks automatic continuation.
- Researcher: allow-listed documentation fetch, robots policy, rate limiting, 24-hour cache, untrusted-text stripping, and snippets with URL and fetch date. Redirects and off-list links are not followed.
- Memory: atomic `PLAN.md`, `MEMORY.md`, `DECISIONS.md`, and `QUOTA.md` files per session with size caps and secret redaction; `ops memory show|compact`.
- Checkpoint and resume: SQLite (WAL) metadata plus 0600 patch files; `ops resume` continues from the saved step index with no duplicate edits.
- Compaction: keeps system rules, task, pinned items, last K turns, decisions, files touched, failing tests, and next action; falls back to deterministic trimming when the summary is too large.
- Tool-format normalisation: OpenAI, Gemini, and text-JSON definitions/calls/results with deterministic id repair, malformed-input rejection, and stable round trips on the ten fixtures.
- Forced-limit demo: provider A returns 429 mid-task, Ops checkpoints, switches to provider B, finishes, and verification passes; `ops agent demo` renders the result.
- Gateway and CLI: `/v1/ops/agents/run`, `/resume`, `/cancel`, `/events`, `/v1/ops/checkpoints/{session}`, `/v1/ops/memory/{session}`, `/v1/ops/research`, plus `ops agent`, `ops memory`, and `ops checkpoint` commands.

## Acceptance

| Requirement | Result |
|---|---|
| Orchestrator completes a multi-step mock task with Planner + Verifier + Reviewer | covered by unit tests; verification and review hooks run in the step loop |
| Tool normalisation round trip on all 10 fixtures | 9 valid fixtures pass; `conversation_07` malformed arguments are rejected |
| Kill/restart/resume with no duplicate edits | checkpoint store and resume tests cover step continuation and patch integrity |
| Compaction tests pass; token reduction recorded | 348 to 208 tokens, 40.2% reduction, 69 messages dropped in the recorded fixture |
| Researcher only touches allow-listed domains | allow-list, blocked-domain, untrusted-content, and redirect tests pass |
| Forced-limit demo recorded | provider A fails 3 times, provider B handles 3 calls, 4 checkpoints, verification passes |

## Evaluation

- Run: `eval/notebooks/part06_handoff.md`.
- Tool fixtures: `tests/fixtures/conversations/conversation_01..10_*.json`.
- Compaction fixture: 73 messages including 24 tool loops; before 348 tokens, after 208 tokens.
- Forced-limit demo: `ops agent demo` or `run_forced_limit_demo(...)`; state `DONE`, tokens used 359, model switches `demo-a/demo-a/strong:rate_limit`.
- No live provider, network, or key was used.

## Verification

- `pytest -q`: 143 passed.
- `ruff check .`: all checks passed.
- `ruff format --check .`: all 189 files formatted.
- `mypy src/ops`: success, no issues in 96 source files.
- `pre-commit run --all-files`: ruff check, format, mypy, and pytest hooks passed.

## Risks and deferred work

- The ten conversations are sanitised synthetic fixtures, not captured production logs; they cover the required shapes but not every provider quirk.
- Checkpoint resume is tested at the store and orchestrator boundary; a real `kill -9` of the gateway process was not performed in this offline session.
- Compaction uses a deterministic character-based token estimate, not a provider tokenizer.
- The forced-limit demo uses mock providers; a live 429 from a real free model remains blocked by offline-only scope.
- Risk review is advisory for medium findings and blocking only for high severity or provider mismatch.
- The full cost gate, privacy gate, deadline planner, and web dashboard land in PART_07 onward.

## Next handoff

`inputs/day07_inputs.md` records the default deadline scenarios, paid cap of 0, private-path assumptions, and provider training notes. PART_07 should keep every ETA labelled as an estimate with confidence, never call paid models in `free_only`, and treat unknown/feedback provider policies as unsafe for private work.

## Suggested commit message

`feat: implement agent orchestration, checkpointing, and tool handoff`
