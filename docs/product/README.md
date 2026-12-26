# OPS Studio — Product Specification (P01)

This directory is the product source of truth for the next development phase. It is grounded in
the **existing** repository, which is being evolved rather than rebuilt (see
[`docs/decisions/ADR-0001-evolve-existing-repo.md`](../decisions/ADR-0001-evolve-existing-repo.md)).

## Reading order

1. [`research.md`](research.md) — what we studied and how confident we are.
2. [`prd.md`](prd.md) — vision, users, goals, and non-goals.
3. [`feature-matrix.md`](feature-matrix.md) — capability-by-capability status with code evidence.
4. [`personas-and-journeys.md`](personas-and-journeys.md) — the 20 required journeys and gaps.
5. [`user-stories.md`](user-stories.md) — stories and acceptance criteria.
6. [`requirements.md`](requirements.md) — functional and non-functional requirements.
7. [`mvp-scope.md`](mvp-scope.md) — the free/local MVP boundary.
8. [`roadmap.md`](roadmap.md) — P03–P14 delivery plan.
9. [`acceptance-criteria.md`](acceptance-criteria.md) — release gates and evidence commands.
10. [`route-parity.md`](route-parity.md) — React-to-classic route parity checklist (P04).
11. [`exclusions.md`](exclusions.md) — what this product deliberately does not do.

Architecture and decisions live in [`docs/architecture`](../architecture/) and
[`docs/decisions`](../decisions/). Progress notes live in [`docs/progress`](../progress/).

## Status legend

| Status | Meaning |
|---|---|
| **Implemented** | Present in code with tests; safe to build on. |
| **Partial** | Present but incomplete, single-user only, or not exposed in the UI. |
| **Missing** | Not implemented. Do not describe it as working. |
| **Excluded** | Deliberately out of scope; see [`exclusions.md`](exclusions.md). |

## Rules for these documents

- Every claim about current behaviour must cite a path under `src/`, `web/`, `desktop/`,
  `extensions/`, or `tests/`.
- Unknowns are written as **UNKNOWN**, never as assumed requirements.
- No proprietary code, branding, or copy is reproduced from the tools we study.
- The budget is ₹0: specifications must not depend on paid services.
