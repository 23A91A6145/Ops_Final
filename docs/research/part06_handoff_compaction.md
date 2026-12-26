# PART_06 research — checkpoints, resume, and compaction

## Sources reviewed

- SQLite WAL mode: https://www.sqlite.org/wal.html
- OpenAI cookbook, memory compaction:
  https://developers.openai.com/cookbook/examples/agents_sdk/building_reliable_agents_memory_compaction
- Ops plan `PART_06.md` tasks T-6.6 and T-6.7.

## Checkpoint model

A checkpoint is written after every completed step. It contains:

- session id, run id, step index, timestamp;
- compact summary and open TODO list;
- files touched and the last diff as a patch file;
- last router decision (selected provider/model, reason, switches);
- verification status and failing test names;
- a JSON payload for forward-compatible fields.

SQLite is the index; patches and snapshots live under
`storage.checkpoints/<session>/`. Writes use a temporary file plus `os.replace` and
mode `0600`. The database enables WAL, `busy_timeout`, and `synchronous=NORMAL` so a
gateway restart does not corrupt an in-flight run.

## Resume semantics

`resume(session_id)` loads the newest checkpoint and skips steps whose index is at or
below the saved step index. Any executor that has already produced a side effect is
not called again. If the process died after a step but before the checkpoint commit,
the step is retried; the patch id is used to detect and avoid applying the same patch
twice.

## Compaction model

When history exceeds the trigger or the next model has a smaller context, the
compactor keeps:

1. system rules;
2. the task statement;
3. pinned items;
4. the last K turns verbatim;
5. a structured summary of decisions, files touched, failing tests, and next action.

Older turns are replaced by the summary block. The compactor is deterministic and
offline. It records token counts before and after so the test suite can assert the
reduction and the canned strong-model task still completes.

## Safety notes

- No secret values enter checkpoints or memory files; secret-like values are redacted.
- Checkpoints contain user task text and diffs, so they are local-only and `0600`.
- Compaction never drops the task statement or pinned safety rules.
