# PART_06 handoff evaluation notebook

Offline mock-only evaluation for PART_06 agents, compaction, tool formats, and forced-limit resume. No live provider calls, network, or API keys were used.

## Tool-format fixtures

Source: `tests/fixtures/conversations/*.json`.

Command:

```bash
.venv/bin/python -m pytest -o addopts= -q tests/unit/test_part06_handoff.py
```

Result: **7 passed**.

| Fixture | Shape | Calls | Results | Outcome |
|---|---|---:|---:|---|
| `conversation_01_openai` | OpenAI | 1 | 1 | round trip |
| `conversation_02_gemini` | Gemini | 2 | 1 | round trip |
| `conversation_03_text_json` | text-JSON | 1 | 1 | round trip |
| `conversation_04_openai_multi` | OpenAI | 2 | 2 | round trip |
| `conversation_05_gemini_results` | Gemini | 2 | 2 | round trip |
| `conversation_06_text_json_fenced` | text-JSON | 1 | 1 | round trip |
| `conversation_07_openai_malformed` | OpenAI | 1 | 0 | rejected with `ToolFormatError` |
| `conversation_08_gemini_noid` | Gemini | 1 | 1 | id repaired, round trip |
| `conversation_09_openai_error` | OpenAI | 1 | 1 | error flag preserved |
| `conversation_10_text_json_list` | text-JSON | 2 | 2 | round trip |

Coverage: 13 calls and 12 results across OpenAI, Gemini, and text-JSON; 9 valid fixtures preserve name, arguments, id, and result error state through A -> B -> A.

## Compaction

Fixture: 73 chat messages including 24 assistant/tool/user loops.

Command:

```bash
.venv/bin/python - <<'PY'
from ops.handoff.compactor import ContextCompactor
messages=[{"role":"system","content":"system rules"},{"role":"user","content":"TASK: fix retry tests"}]
for i in range(24):
    messages.append({"role":"assistant","content":f"turn {i}: inspected file_{i}.py"})
    messages.append({"role":"tool","content":f"FAILED test_{i} ... error"})
    messages.append({"role":"user","content":f"continue {i}"})
r=ContextCompactor(trigger_tokens=100,keep_last_turns=4,summary_max_chars=2000).compact(
    messages,task="TASK: fix retry tests",pinned=["Do not edit secrets.env"],token_budget=500,
    files_touched=["src/retry.py"],failing_tests=["test_retry"],
    decisions=["Use the existing retry helper"],next_action="run pytest")
print(r.before_tokens, r.after_tokens, r.dropped_messages)
PY
```

Result: **348 -> 208 tokens, 40.2% reduction, 69 messages dropped**. The compacted text still contains the task, pinned rule, failing test, and next action. A strong mock model still completes the canned task after compaction.

## Forced-limit resume

Command:

```bash
ops agent demo --mock
```

Equivalent test: `tests/unit/test_part06_agents.py::test_forced_limit_demo_switches_provider`.

Recorded mock run with an injected passing verifier:

| Metric | Value |
|---|---|
| Final state | `DONE` |
| Provider A rate-limit failures | 3 |
| Provider B calls | 3 |
| Checkpoints | 4 |
| Tokens used | 359 |
| Model switch | `demo-a/demo-a/strong:rate_limit` |
| Verification | `pytest: passed` |

Plain-language explanation: provider A hit a rate limit, Ops checkpointed after the step, switched to provider B, and finished the plan without duplicating edits.

## Orchestration and safety checks

- Orchestrator tests cover planner fallback, step ordering, review blocking, cancellation, budget exhaustion, memory writes, event history, and resume from a saved checkpoint.
- Researcher tests cover allow-listed fetch, blocked domain, redirect refusal, instruction stripping, cache reuse, and official-doc URL selection.
- Memory tests cover atomic writes, size caps, secret redaction, compaction, and session isolation.
- Gateway tests cover agent run, resume, cancel, events, checkpoint, memory, and research endpoints.
- CLI tests cover `agent run`, `agent demo`, `memory show|compact`, and `checkpoint list|show`.

## Risks

- The fixtures are sanitised synthetic conversations; real provider logs may expose extra malformed shapes.
- Token counts use a deterministic character estimate rather than a provider tokenizer.
- The demo is mock-only; live free-tier 429 behaviour remains unverified.
- A real process-kill test was not run; resume is validated at the store and orchestrator boundary.
