# Security status

> **Historical progress snapshot.** Current security boundaries and residual risks: `docs/architecture/security-boundaries.md`, `SECURITY.md`, and `P13_GATE.md`.

- P05 critical auth defects and P06.2 medium findings are closed locally with regression tests;
  evidence in `P04_P05_GATE.md`, `P06_GATE.md`, and `SECURITY_GAP_ANALYSIS.md`.
- P06 adds workspace/user ownership to task and checkpoint rows and enforces cross-workspace
  filtering across `/api/v1`, file roots, studio controls/reports/SSE, memory/decisions, and
  agent resume.
- Router resilience and Router Lab add no new secret handling. Comparisons require CSRF/session
  as configured, redact errors, and store only task/output digests plus usage metrics—never prompt
  text or completions.
- P10 workspace tools enforce rooted paths, traversal/absolute/binary/secret write rejection,
  bounded atomic writes, allow-listed terminal execution with metachar rejection/timeout/output
  cap/audit, clone URL validation, and single-use approvals for destructive/remote Git operations.
  Terminal execution is bounded, not a sandbox; no penetration test or security certification is
  claimed.
- Residual limits and unverified boundaries are listed in `P06_GATE.md` and
  `docs/progress/KNOWN_ISSUES.md`.
