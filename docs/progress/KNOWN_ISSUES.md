# Known issues

> **Historical progress snapshot.** Current known gaps and external blockers: `PROJECT_STATUS.md`, `TECHNICAL_DEBT.md`, and `docs/architecture/current-state.md`.

- PostgreSQL migration execution is not verified; only SQLite was exercised.
- `/api/v1` has read surfaces plus bounded run-creation and approval-decision mutations with SQLite-backed `Idempotency-Key` replay/conflict handling; remaining façade mutations and physical repository cutover are pending.
- Legacy `tasks` still backs `/api/v1/runs` and conversation/message read models until repository cutover.
- Live provider smoke, multi-user trials, desktop native packaging, macOS/Windows runners, and release artifacts are unavailable in this environment.
- Embedding adapters are not implemented; scoped local indexing uses deterministic hash embeddings that are opt-in, while provider-backed embedding quality remains unverified. Capability flags for embeddings are declaration/metadata only.
- In-UI live provider probe is not wired; the admin+CSRF `/probe` endpoint exists and returns catalog/status evidence, while Studio **Check** remains configuration-only.
- No external penetration test, security certification, or exhaustive formal IDOR audit has been performed.
- Email verification is recorded but not enforced as a login prerequisite in the current local-account policy.
- Router Lab measured comparisons require a signed-in session and mock/fixture transports in tests; no live external multi-provider comparison has been run without operator credentials. Circuit breaker state is in memory and resets on gateway restart. All documented React routes are now service-backed (including `/models`, `/planner`, `/insights`, and `/extensions` as of 2026-12-20); classic Studio remains the fallback and full account/settings parity depth is incremental.
- Workspace terminal commands are allow-listed and bounded (metachar/traversal rejection, timeout, output cap), but run with the gateway user's permissions and are not a secure sandbox. Workspace rollback covers editor saves recorded in workspace history, not agent-applied diffs.
