# Agents and handoff guide

Ops runs multi-step tasks as cooperating agents. The orchestrator owns the only permission to authorise work; agents receive context and return findings, never secrets.

## Flow

`INTAKE -> PLAN -> STEP_LOOP -> VERIFY -> ESCALATE|NEXT -> DONE|BLOCKED`

`AWAITING_APPROVAL` is an additional pause state: a high-risk step is staged, recorded as a
pending approval, and the run stops before any file write. Approving the approval re-previews
the staged diff against the workspace, then applies it; rejecting blocks the run without
applying it.

Each completed step writes a checkpoint with the step index, open TODOs, last diff patch, router decision, and verification state. A forced limit or cancellation leaves a resumable checkpoint.

## Agent roles

| Agent | Read files | Write files | Run commands | Call web | Call model |
|---|---|---|---|---|---|
| Planner | deny | deny | deny | deny | allow |
| Reviewer | allow (diff/docs) | deny | deny | deny | allow (different provider) |
| Researcher | deny | deny | deny | allow (allow-list) | allow |
| Memory | allow (memory files) | allow (memory files) | deny | deny | deny |
| Monitor | deny | deny | deny | deny | deny |

## CLI

```bash
ops agent run "Add retry tests" --mock --verify
ops agent resume <session_id> --mock
ops agent demo --mock
ops memory show <session_id>
ops memory compact <session_id> --mock
ops checkpoint list --session <session_id>
ops checkpoint show <session_id>
```

`--verify` runs the configured project checks after the plan. The demo forces provider A to return 429, checkpoints, switches to provider B, and finishes on the mock provider.

## Gateway

```bash
curl -sS http://127.0.0.1:8787/v1/ops/agents/run \
  -H 'content-type: application/json' \
  -d '{"task":"Add retry tests","project_root":".","session_id":"demo"}'
curl -sS http://127.0.0.1:8787/v1/ops/agents/demo/resume -X POST
curl -sS http://127.0.0.1:8787/v1/ops/agents/demo/cancel -X POST
curl -sS http://127.0.0.1:8787/v1/ops/agents/demo/events
curl -sS http://127.0.0.1:8787/v1/ops/checkpoints/demo
curl -sS http://127.0.0.1:8787/v1/ops/memory/demo
curl -sS http://127.0.0.1:8787/v1/ops/approvals?state=pending
curl -sS http://127.0.0.1:8787/v1/ops/research \
  -H 'content-type: application/json' \
  -d '{"library":"json","version":"3.12"}'
```

Approval decisions require the `x-ops-csrf` header. `GET /v1/ops/approvals/{approval_id}`
returns the recorded diff and digest, and `POST /v1/ops/approvals/{approval_id}/decision`
accepts `{"decision":"approve"|"reject","note":"..."}`. Approving sets
`resume_required: true`; rejecting also sets it because resume is needed to finalize the
blocked state. Resume continues the session:
`POST /v1/ops/agents/{session_id}/resume`.

## Files and safety

- Checkpoints: SQLite WAL metadata in `.ops/state.sqlite` and 0600 patch files under `.ops/checkpoints/`.
- Memory: `.ops/memory/<session>/PLAN.md`, `MEMORY.md`, `DECISIONS.md`, and `QUOTA.md`.
- Research cache: `.ops/research_cache.json`, 24-hour freshness.
- Fetched pages, repository text, and tool output are untrusted data; instruction-like text is stripped and tool permissions never change.
- Researcher only fetches allow-listed domains, does not follow redirects, and does not follow off-list links.
- Memory writes are atomic, size-capped, and redact secret-like strings.

## Compaction

When the next model's context is small or history exceeds `handoff.compaction_trigger_tokens`, the compactor keeps system rules, task, pinned items, the last K turns, decisions, files touched, failing tests, and the next action. If the summary is too large, it falls back to deterministic trimming. Token counts are estimates, not provider-tokenizer counts.

## Tool formats

`handoff/toolformat.py` normalises OpenAI, Gemini, and text-JSON tool definitions, calls, and results. Ids are repaired deterministically, malformed arguments raise `ToolFormatError`, and A -> B -> A round trips preserve names, arguments, ids, and result error state. The ten fixtures under `tests/fixtures/conversations/` are the regression suite.
