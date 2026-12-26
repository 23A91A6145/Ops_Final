# ADR-0006: Untrusted output, consent, and allow-lists

- **Status:** Accepted
- **Date:** 2026-12-05

## Context

The product runs model-generated code and tool calls, consumes provider responses, and reads repo
files, uploads, and web content. Any of these can carry prompt injection or malicious instructions.

## Decision

Treat all model output, provider responses, retrieved content, uploads, and tool output as
**untrusted data**. Cross into trusted code only through schema validation and allow-lists.
Mediate execution through rooted file tools and an allow-listed command runner with size/time caps.
Require explicit approval for paid spend, high-risk mutations, and Git/deploy actions. Maintain an
append-only audit trail and redact secrets everywhere.

## Consequences

- Tool calls are validated; untrusted text can never change permissions or policy.
- Approval gates add friction for risky operations by design.
- Some operations (remote push, arbitrary shell) are intentionally excluded.
- Security tests become mandatory for new tools.

## Alternatives considered

- **Trust model output / auto-run:** rejected — unsafe.
- **Disable safety for speed:** rejected — violates the trust model.

## Evidence

`gate/privacy.py`, `gate/cost_gate.py`, `verifier/runner.py`, `agents/workspace.py`,
`docs/architecture/security-boundaries.md`.
