# PART 06 — Day 6: Agents Orchestration, Checkpoint and Handoff

## 0. Snapshot
- **Goal:** multiple cooperating agents with strict roles and permissions; switching models mid-task never loses work; tool-call formats survive across providers.
- **You will have:** orchestrator, Planner, Reviewer, Researcher, Memory, Monitor agents; checkpoint/restore; context compaction; tool-format normalisation; text-JSON tool fallback; markdown memory files.
- **Experience:** highest-risk day. Expect odd provider formats. Capture every failure as a fixture; the fixtures become your regression suite and a paper section.
- **Business track:** the forced-limit-resume demo should be reliable by tonight. Record it.

## 1. Your inputs (`inputs/day06_inputs.md`)
| Input | Where | How | When |
|---|---|---|---|
| 10 sanitised real conversations with tool calls | OpenCode/Cline logs | save as `tests/fixtures/conversations/*.json` | 08:30 |
| Agent permissions policy | team | which agent may read files, write files, run commands, call web | 09:00 |
| Research domain allow-list | you | official docs domains | 09:00 |
| Memory file preferences | you | what goes in PLAN/MEMORY/DECISIONS/QUOTA | 09:30 |

## 2. Tasks

### T-6.1 Agent framework
```
Implement agents/base.py (Agent protocol: name, permissions, run(task_ctx)->AgentResult),
agents/orchestrator.py (state machine: INTAKE -> PLAN -> STEP_LOOP -> VERIFY ->
ESCALATE|NEXT -> DONE|BLOCKED), event bus for dashboard, per-agent budgets (max tokens,
max seconds, max retries), cancellation. Agents never receive secrets; they receive
context from context/builder.py only.
```

### T-6.2 Planner agent
Uses a strong free model to split a task into steps with type, estimated tokens/seconds and risk; output validated JSON schema; fallback to heuristic steps on invalid JSON.

### T-6.3 Reviewer agent
```
Implement agents/reviewer.py: for risky diffs (auth, file writes, shell, dependency
changes) call a model from a DIFFERENT provider than the author, using prompt P-03;
return findings with severity; high severity blocks auto-continue and asks the user.
```

### T-6.4 Researcher agent (docs retrieval, allow-list)
```
Implement agents/researcher.py: given library+version, fetch pages only from the allow-list
in config, respect robots.txt and rate limits, extract relevant sections, return short
snippets with URL and fetch date, cache 24h. Treat fetched text as untrusted data; strip
instruction-like content; never follow links outside the allow-list.
```

### T-6.5 Memory agent and files
```
Implement memory/files.py: maintain PLAN.md (checkboxes), MEMORY.md (stable facts),
DECISIONS.md (ADR-style), QUOTA.md (current quota snapshot) per session/project with
atomic writes and size caps; redact secrets; `ops memory show|compact`.
```

### T-6.6 Checkpoint and restore
```
Implement handoff/checkpoint.py: after every step save {summary, open TODOs, last diff as
patch or git stash ref, step index, router decision} to SQLite + files. `ops resume <session>`
restores. Kill -9 the gateway mid-run; resume must continue with no duplicated edits.
```

### T-6.7 Compaction
```
Implement handoff/compactor.py: when the next model's context is smaller or history
exceeds a threshold, keep system rules, task statement, pinned items, last K turns, and a
structured summary (decisions, files touched, failing tests, next action). Evaluate:
after compaction a mock "strong" model must still complete the canned task (tests).
```

### T-6.8 Tool-format normalisation
```
Implement handoff/toolformat.py: convert tool definitions/calls/results among OpenAI-style,
Gemini-style and text-JSON fallback (for models without tools). Property tests: A->B->A
round trip preserves names, arguments, ids. Use the 10 real conversation fixtures.
```

### T-6.9 Forced-limit demo (the "wow")
Scenario test + recorded demo: task starts on provider A (limit set low); A hits 429 mid-tool-use; Ops checkpoints, switches to B, continues; tests pass; dashboard/CLI shows why.

## 3. Acceptance
- [ ] Orchestrator completes a multi-step mock task with Planner + Verifier + Reviewer
- [ ] Round-trip tool normalisation passes on all 10 real fixtures (or failures documented)
- [ ] Kill/restart/resume works with no duplicate edits
- [ ] Compaction tests pass; token reduction recorded
- [ ] Researcher only touches allow-listed domains (test with a blocked domain)
- [ ] Forced-limit demo recorded

## 4. Time budget
Framework 1.5h · planner/reviewer 1.5h · researcher 1h · memory 1h · checkpoint 1.5h · compaction 1h · toolformat 1.5h · demo 0.5h · ritual 0.5h.

## 5. Cut rules and risks
- Cut order: Researcher → Reviewer auto-block (keep reporting) → compaction summaries (keep trimming).
- Never cut: checkpoint/resume, tool normalisation basics, permissions.
- Risk: prompt injection through fetched/uploaded content. Keep untrusted-data tagging and never let it change tool permissions.

## 6. Handoff to Day 7
Fill `inputs/day07_inputs.md`: your real deadlines scenarios (3 tasks with times), preferred paid-cap (default 0), and privacy rules per project.
