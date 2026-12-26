# Security Verification Report

Date: 2026-12-19 (local)  
Status: **PARTIAL / NOT READY**

## Verified (local evidence)

- Auth/session/CSRF negative regressions: `tests/unit/test_p13_security_regressions.py` PASS.
- Workflow/memory isolation and invalid payload cases: PASS (P13 regressions + e2e smoke).
- React protected-route redirect on signed-out access: PASS (`apps/web/src/App.tsx` RequireAuth; e2e).
- Logout clears API session and blocks protected workflow API: PASS (e2e).
- Inbound rate limiting added (memory backend default; Redis backend abstraction): 9 tests PASS; bounded load smoke shows 429 + Retry-After.
- Secret redaction patterns / safe URL validation: code-inspected in providers; no secret-leak e2e.
- Dependency audit: `npm audit --omit=dev --audit-level=high` → 0 vulnerabilities.
- Gitleaks configured in CI (workflow); not executed on GitHub in this session.

## Security controls present (code)

- PBKDF2 password hashing, hashed session tokens, CSRF token checks, role checks, login lockout (`src/ops/auth/service.py`, gateway guards).
- Origin/host guard, body size limit, security headers/CSP for `/app` and `/next` (`src/ops/gateway/app.py`).
- Workspace path validation + terminal runner allow-list/arg checks (`src/ops/agents/workspace.py`, `src/ops/verifier/runner.py`).

## Gaps / risks

- **Not a penetration test / security certification.**
- **Rate limiter is not distributed-verified in production** (Redis backend simulated only; no real Redis/multi-host test). Memory backend is per-process.
- **`/v1/chat/completions` has no local session `_guard`** after first-user setup (OpenAI-compat behavior; product/security decision required).
- Remote Basic-auth lockout is process-local only.
- No DAST/fuzzing/abuse campaign evidence.
- No sandbox OS isolation proof; terminal execution is bounded but not a sandbox.
- PostgreSQL runtime security not verified.
- No real-provider credentialed security test.

## Decision

**NOT READY** for security signoff beyond local beta controls.
