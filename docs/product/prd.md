# Product Requirements Document — OPS Studio

**Version:** 0.2 (P01) · **Date:** 2026-12-05 · **Status:** Draft for review

## 1. Vision

OPS Studio is an open-source, local-first AI software engineering platform. It gives developers a
coding agent that plans, edits, verifies, and explains its work **under real provider limits**, with
explicit privacy and cost controls. OPS is not a model vendor and not a generic chatbot: it is the
control plane between coding agents, models, repositories, and verification.

## 2. Problem

Developers using coding agents hit four recurring failures:

1. **Quota exhaustion mid-task.** Free and local models have request/token windows; agents stall
   without warning or state.
2. **Opaque routing.** It is unclear which model ran a step, why, and whether it was allowed.
3. **Unsafe automation.** Agents can edit files or run commands without review, and prompt
   injection can turn repository content into instructions.
4. **Unverifiable completion.** "Done" is often a model claim, not a passing test or diff review.

## 3. Target users

- Individual developers on constrained or free tiers.
- Students and learners running local models (Ollama).
- Open-source contributors working across repositories.
- Independent developers who need reviewable automation.
- Small teams that self-host a shared gateway on a trusted network.

## 4. Jobs to be done

- "Help me finish this coding task before my free quota resets."
- "Show me exactly what the agent changed and prove it passes tests."
- "Keep my private code away from providers that train on prompts."
- "Let me use my local model first and only ask before spending money."
- "Give me one workspace for planning, editing, running, and reviewing."

## 5. Goals

| ID | Goal | Measure |
|---|---|---|
| G1 | Complete coding tasks within configured quota | Task completion with no quota violation in mock/soak tests |
| G2 | Explain every routing decision | Explain record for each decision; UI exposes it |
| G3 | Keep private content local by default | Private paths forced away from feedback/paid providers |
| G4 | Require consent before paid spend | No paid call without consent token and cap |
| G5 | Verify work, not claims | Diffs reviewed; tests run when configured; failures surfaced |
| G6 | Professional, accessible UI | Keyboard paths, no overflow, labelled controls, reduced motion |

## 6. Non-goals (MVP)

- Multi-tenant SaaS with billing and payment processing.
- Automatic account/key rotation to bypass provider limits.
- Unsupervised arbitrary host shell execution.
- Automatic publishing/deployment to third-party infrastructure.
- Training or fine-tuning models.
- Claiming benchmark superiority without sourced, reproducible evidence.

See [`exclusions.md`](exclusions.md).

## 7. Product principles

1. **Truthful by design.** Estimates are labelled; unknown stays unknown; no fake features.
2. **Local-first.** Loopback by default; local models and local storage are the primary path.
3. **Approval-gated.** Consequential operations (paid calls, writes, destructive actions) require
   explicit consent.
4. **Explainable.** Every routing/agent decision has a record.
5. **Untrusted by default.** Model output, tool output, uploads, and web content are data.
6. **Boring reliability.** Bounded retries, timeouts, checkpoints, and cancellation.

## 8. Personas (summary)

See [`personas-and-journeys.md`](personas-and-journeys.md).

- **Aarav** — solo indie developer, free tiers, wants speed and no surprise spend.
- **Meera** — CS student, local Ollama, wants to learn and inspect decisions.
- **Rohan** — OSS contributor, cross-repo, wants safe multi-file edits and review.
- **Sana** — freelance developer, client code, privacy-sensitive, wants local-only mode.
- **Dev team (2–5)** — self-hosted shared gateway, wants audit and role separation (future).

## 9. MVP definition (summary)

A self-hosted, single-operator Studio that:

- signs in locally with a first-run admin account;
- connects mock/free/local providers and discovers models;
- plans a task against a deadline and routes under quota/privacy/consent;
- runs a coding session with plan → edit → review → verify;
- shows diffs, evidence, decisions, quota, and usage;
- edits workspace files and builds a redacted export preview;
- runs on the existing FastAPI gateway and vanilla Studio, with a React app added in parallel.

Full boundary: [`mvp-scope.md`](mvp-scope.md).

## 10. Success criteria

- A new developer can install, start, sign in, connect Ollama, and complete a mock/local coding
  task using only documented commands.
- No paid request occurs without consent and a cap.
- Every routing decision is explainable from stored data.
- The new React shell reaches parity with the Studio routes before cutover.
- Full test suites and docs build pass; limitations are documented.

## 11. Positioning and messaging guardrails

- OPS **complements** OpenCode, Cursor, Codex, Antigravity, and gateways; it does not claim to be
  better than them.
- Do not claim production SaaS readiness, benchmark wins, or sandbox security without evidence.
- Say "beta", "self-hosted", and "free/local first".
