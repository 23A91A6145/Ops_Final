# ADR-0004: Modular monolith with a typed agent state machine

- **Status:** Accepted
- **Date:** 2026-12-05

## Context

The gateway and agent features are cohesive and share data. The orchestrator already models an
explicit state machine (`INTAKE`, `PLAN`, `STEP_LOOP`, `VERIFY`, `ESCALATE`, `NEXT`, `DONE`,
`BLOCKED`) with checkpoints and cancellation. Introducing microservices now would add operational
cost without a demonstrated scaling need and would fragment trust boundaries.

## Decision

Keep a **modular monolith** with clear module boundaries (gateway, auth, providers, router, agents,
tools, memory, store) and enforce dependency rules. Formalize the orchestrator as a typed state
machine with checkpoints, bounded retries, typed SSE events, and explicit approval states
(`AWAITING_APPROVAL`, `FAILED`) added compatibly. Services may be extracted later if a concrete
need appears.

## Consequences

- Single deployable; simpler local and desktop operation.
- Business logic lives in services shared by all API surfaces (ADR-0007).
- Module boundaries must be tested (no core → gateway imports).
- Extraction to services remains possible behind existing interfaces.

## Alternatives considered

- **Microservices now:** rejected — premature complexity, no proven need, harder ₹0 local run.
- **Ad-hoc scripts without a state model:** rejected — loses resumability/auditability.

## Evidence

`src/ops/agents/orchestrator.py` (`OrchestratorState`), `handoff/checkpoint.py`, `gateway/*`.
