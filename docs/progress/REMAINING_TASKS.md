# Remaining tasks

> **Historical progress snapshot (superseded).** Current sequence and evidence: `REMAINING_WORK.md`, `P13_GATE.md`, and `docs/architecture/current-state.md`.

P08 (existing roadmap P08 / latest prompt P10) was **accepted locally 2026-12-18** (`P08_GATE.md`):
bounded retries/backoff with `Retry-After`, per-model circuit breaker, explain attempts/retries,
measured Router Lab endpoints plus React `/quota` + `/router` and classic Studio panels, and
paid/private invariants pass. Live external provider comparisons with user-provided credentials
remain pending and are not claimed.

P09 (existing roadmap P09 / latest prompt P11) was **accepted locally 2026-12-18** (`P09_GATE.md`):
persistent approval records, `AWAITING_APPROVAL`, staged apply on approval, reject/drift
blocking, task id on runs/checkpoints, gateway approval endpoints, React `/mission` approval
inbox, and contracts/SDK approval types are verified. Live external provider smoke remains an
explicit user-credential step and is not claimed.

P10 (existing roadmap P10) **gate passed locally 2026-12-19** (`P10_GATE.md`): guarded workspace
files/search/terminal, Monaco workspace tab, Git status/diff/stage/commit, clone/branch import,
approval-gated destructive Git operations, and conflict-checked rollback with audit. Acceptance
pending explicit review.

P11 (existing roadmap P11) **gate passed locally 2026-12-19** (`P11_GATE.md`): per-user/project
memory isolation, deletion/clear, ignore-aware scoped FTS5 index, opt-in deterministic local
embeddings, poisoning/evidence-not-policy tests, React `/memory`, and classic Studio Memory view.
Acceptance pending explicit review.

P12 SDLC workflows implemented locally (gate pending review). Next after P11/P12 review: **P13 QA/security hardening**.

Later: P13 QA/security, P14 release/desktop.
Full dependency order: `REMAINING_WORK.md`.
