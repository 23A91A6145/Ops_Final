# PART_06 research — agent orchestration

## Sources reviewed

- OpenAI Agents SDK, multi-agent orchestration:
  https://openai.github.io/openai-agents-python/multi_agent
- OpenAI cookbook, reliable agents with memory compaction:
  https://developers.openai.com/cookbook/examples/agents_sdk/building_reliable_agents_memory_compaction
- OWASP GenAI, LLM01:2026 prompt injection:
  https://genai.owasp.org/llm2026/llm012026-prompt-injection/
- Ops internal rules: `AGENTS.md`, `plan/PART_06.md`, `plan/OPS_PROMPT_PLAN.md`.

## Design decisions

1. **Explicit state machine, not free-form agents.** The orchestrator owns
   `INTAKE -> PLAN -> STEP_LOOP -> VERIFY -> ESCALATE|NEXT -> DONE|BLOCKED`.
   Agents return typed results; they do not mutate global state or call each other.
2. **Handoffs are data, not hidden control flow.** Each handoff carries a compact
   summary, open TODOs, step index, router decision, files touched, and a patch
   reference. The next model can resume without replaying every token.
3. **Least privilege per agent.** Planner may call a model, Reviewer may read diffs
   and call a different provider, Researcher may fetch only allow-listed domains,
   and no agent receives secrets. Tool permissions are checked by the orchestrator,
   never by model text.
4. **Budgets are hard caps.** Each agent gets max tokens, seconds, and retries.
   The orchestrator also has a run-level step budget and cancellation token. Budget
   exhaustion produces `BLOCKED`, not an unbounded retry loop.
5. **Review is independent.** Risky diffs are reviewed by a provider different from
   the author. High severity findings stop automatic continuation and surface a
   user-facing block. This follows the separation-of-duties pattern in the sources.
6. **Events are append-only and redacted.** The event bus emits structured events for
   a future dashboard. It never receives raw secrets or full prompt text.
7. **Untrusted text is labelled.** Uploaded files, tool output, web snippets, and
   conversation content are data. Prompt injection inside them cannot change agent
   permissions or trigger tools.

## Failure modes captured

- Provider 429 / quota exhaustion during a step.
- Planner returns invalid JSON or an oversized plan.
- Reviewer provider equals the author provider.
- Researcher fetch outside allow-list, robots disallow, or redirect attempt.
- Checkpoint exists but the current step already completed.
- Context shrinks when switching to a smaller provider.
- Tool call uses Gemini or text-JSON shape instead of OpenAI shape.
