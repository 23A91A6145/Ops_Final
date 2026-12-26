# P11 Acceptance Report (Memory / RAG)

Date: 2026-12-19  
Decision: **ACCEPTED (local evidence-based)** with explicit limits.

> **Latest verification note (2026-12-19, after Phase A):** full local run `387 passed, 1 skipped`, `84.66%` coverage; ruff/format 450 files; mypy 139 source files. The 385 count below was this acceptance pass's snapshot. External limits are unchanged.

## Criteria and evidence

| Criterion | Result | Evidence |
|---|---|---|
| Per-user/workspace/project memory isolation | PASS | `src/ops/memory/project.py`, `src/ops/gateway/memory_routes.py`, `tests/unit/test_p11_memory.py`, P13 regressions |
| Memory add/list/delete/clear + session memory delete | PASS | memory routes/store; React `MemoryPage.tsx`; Studio Memory view; e2e memory CRUD (prior) |
| Untrusted memory cannot become policy / poisoning defense | PASS | P11 poisoning tests (gate) |
| Secret redaction / policy-kind rejection | PASS | P11/P13 tests (`invalid_memory_entry` for policy kind) |
| Ignore-aware scoped FTS5 index + migration | PASS | `src/ops/index/store.py`, `retrieve.py`; P11 gate |
| Scoped search/build/status/delete | PASS | memory routes + index store; P11 tests |
| Opt-in deterministic local embeddings | PASS (local deterministic) | P11 gate evidence |
| React/Studio memory parity | PASS | `apps/web/src/pages/MemoryPage.tsx`, `web/studio/*`; web/studio tests pass; Playwright memory form flow passed locally |

## Commands (this session context)
- `.venv/bin/pytest -o addopts="" -q` → 385 passed (includes P11/P13 regressions)
- `npm --prefix apps/web run typecheck && npm --prefix apps/web run test -- --run && npm --prefix apps/web run build` → pass
- `node --test web/studio/tests/*.test.js` → 31 passed

## Limits
- Provider-backed embedding quality/adapters unverified.
- No PostgreSQL runtime.
- Playwright passed locally with system Chrome; GitHub Actions execution not verified.
