# OWASP LLM Top 10 (2025) — OPS assessment (local, evidence-based)

**Date:** 2026-12-19  
**Status:** code/test inspection only. **Not a security certification or penetration test.**

## Scope

Reviewed against current local implementation: gateway auth/session/CSRF/RBAC, workspace path guards, terminal runner, memory/index/context builder, workflow store/APIs, provider secret handling, and P11/P12/P13 regression tests.

## Assessment

| OWASP LLM risk | OPS posture | Evidence | Residual / next action |
|---|---|---|---|
| LLM01 Prompt Injection | Partial mitigation | Memory entries are delimited evidence (`ContextBuilder`), untrusted sources labelled, policy-kind memory rejected, poisoning tests pass (`tests/unit/test_p11_memory.py`). | Add broader prompt-injection corpus tests for tool outputs/uploads/web content; keep evidence-not-policy invariant. |
| LLM02 Sensitive Information Disclosure | Partial mitigation | Secrets redacted in memory/workflow stores and logs patterns; secret store used for provider keys; CSRF/session auth enforced on mutations; workspace isolation tests exist. | Live provider/network egress review and DLP-style output scanning remain unverified. |
| LLM03 Supply Chain | Partial mitigation | `npm audit --omit=dev --audit-level=high` reports 0 vulnerabilities; CI runs lint/type/tests. No SCA policy beyond audit command. | Add pinned SBOM/dependency review policy and CI coverage/security gates (P13 follow-up). |
| LLM04 Data and Model Poisoning | Partial mitigation | Project memory rejects policy kind, labels untrusted sources, redacts secrets, scopes by workspace/user/project root; index excludes secrets/hidden/ignored files. | Provider-backed embeddings/RAG ranking quality unverified; add adversarial corpus/index poisoning tests. |
| LLM05 Improper Output Handling | Partial mitigation | API/UI render structured JSON/text; command outputs treated as data in tests/UI; no shell eval of model output in reviewed paths. | Add explicit output encoding/escaping checks for any future HTML rendering paths. |
| LLM06 Excessive Agency | Partial mitigation | Destructive/remote Git actions require approval tokens; terminal uses allow-list + metachar rejection + timeout/output cap; workflow release-readiness is planning-only. | **Not a sandbox.** OS/container isolation, network egress controls, and full tool sandbox are not proven. |
| LLM07 System Prompt Leakage | Partial mitigation | Context builder separates system/task/plan/rules/evidence; untrusted memory cannot mutate policy blocks (tests). | Add explicit tests for system prompt extraction attempts through agent routes. |
| LLM08 Vector and Embedding Weaknesses | Partial mitigation | Scoped FTS5 index; opt-in deterministic local hash embeddings only; scope-aware search/delete. | Provider embeddings not implemented; semantic relevance/poisoning resistance not verified. |
| LLM09 Misinformation | Partial mitigation | Workflow citations require fact/assumption labels; facts require URL+excerpt; readiness is planning/config check only. | No automated claim verification against sources; human review required. |
| LLM10 Unbounded Consumption | Partial mitigation | Request body limits, bounded workflow/memory/index limits, terminal timeout/output cap, rate-limit/auth lockout in existing controls. | Add explicit concurrency/load tests and per-route rate-limit coverage; CI performance gate not present. |

## P13 evidence (local)

- `tests/unit/test_p13_security_regressions.py`: workflows/memory auth+CSRF+workspace isolation + invalid input normalization.
- Existing P05/P06/P08/P09/P10/P11/P12 tests pass in full suite.
- `scripts/e2e_smoke.mjs`: local CDP/Chrome smoke for signup, onboarding completion, workflow create UI, memory page load.
- No live external provider calls performed.
