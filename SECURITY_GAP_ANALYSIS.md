# Security gap analysis — OPS Studio

- **Date:** 2026-12-18
- **Scope:** code review and test inspection, not a penetration test or certification.
- **Status:** critical P05 findings and medium findings remediated locally with regression tests; P06 accepted locally. Not a penetration test or certification.

## High severity

| Finding | Evidence | Impact | Required fix |
|---|---|---|---|
| Unauthenticated password-reset token disclosure | `src/ops/gateway/studio.py:657-671`, `_token_response` at `:109-116`; historical default was `local_token_delivery=true` in `src/ops/config.py` / `ops.yaml.example` (now false) | Any caller knowing an email obtains a reset token and can take over the account. | Never return reset tokens from `/recover`; use authenticated loopback-only local admin flow or out-of-band delivery. Add regression tests. |
| `onboarding_get` NameError | `src/ops/gateway/studio.py:778-786` | GET onboarding returns 500; primary React/classic route broken. | Assign `session = _session(...)` before use; add API test. |
| Workspace write/search no role check | `src/ops/gateway/workspace_routes.py:86-109` | Viewer can write workspace files and search. | Require `developer` for writes and an explicit minimum for search; add viewer regression tests. |
| Remote auth inferred from bind host | `src/ops/gateway/app.py:153-196` | Loopback-bound service behind proxy bypasses Basic auth/rate limiting. | Require explicit auth policy independent of bind host; document proxy auth. |
| Studio controls global and unscoped | `src/ops/gateway/studio.py:830-881`, `src/ops/gateway/state.py:112-113` | One workspace can pause/pin another session by ID. | Namespace controls by workspace/user and verify ownership. |
| Deletion erases audit trail | `src/ops/auth/service.py:723-762` | No durable record of destructive account deletion; owner path deletes all workspace audit events. | Record deletion event in a preserved audit scope; avoid deleting all audit evidence. |

## P05 remediation status (2026-12-05)

All high-severity findings above are closed locally with regression tests. Evidence and commands
are recorded in `P04_P05_GATE.md`; do not treat this as a production security certification.

| Finding | Status | Evidence |
|---|---|---|
| Unauthenticated password-reset token disclosure | Closed | `/recover` returns no token; local recovery is `ops auth reset`; test asserts absence |
| `onboarding_get` NameError | Closed | GET onboarding API test |
| Workspace write/search missing RBAC | Closed | Viewer write/search 403 tests; developer/owner paths covered |
| Remote auth inferred from bind host | Closed | Configured password enforced; proxied requests require password; regression test |
| Studio controls global/unscoped | Closed | Controls, actions, and paid consent scoped by workspace; isolation test |
| Deletion erases audit trail | Closed | Durable `deletion_events` record written before deletion; regression test |
| Multiple reset tokens remain valid | Closed | Issue/password-change revoke outstanding tokens; regression test |
| Reset consume and password change separate | Closed | Single `BEGIN IMMEDIATE` transaction; weak-password rollback test |
| `_require_role` fails open on `None` | Closed | Fails closed when auth is enabled with no session |

Medium findings from the 2026-12-05 pass were remediated locally during P06.2; evidence is
recorded below. This remains code/test inspection, not a penetration test or certification.

## Medium severity

| Finding | Evidence | Required fix |
|---|---|---|
| Member list exposed to viewers | `auth/session`, `auth/members` in `studio.py` | Restrict full member PII to admin+ or return minimal fields. |
| Lockout enables account enumeration | `authenticate` returns `423` only for known locked accounts | Use uniform generic response/timing behavior. |
| No PBKDF2 work-factor upgrade | `authenticate` uses stored iterations only | Rehash on successful login when stored work factor is below configured value. |
| Weak email validation | `_normalise_email` | Tighten validation with a conservative regex/domain check. |
| Insecure defaults | `secure_cookies=false`, `local_token_delivery=true` | Default secure cookies for non-loopback; disable token delivery by default. |

## P06.2 medium finding closure (2026-12-18)

| Finding | Status | Evidence |
|---|---|---|
| Member list exposed to viewers | Closed locally | `/v1/ops/auth/members` requires admin+; `test_p05_auth_roles.py::test_api_viewer_is_read_only` asserts viewer `403`. |
| Lockout enables account enumeration | Closed locally | Known and unknown emails take the same failure path, perform dummy PBKDF2 work, return `invalid_credentials` until the threshold, then `locked`/`423`; `test_part08_auth.py::test_lockout_after_repeated_failures`. |
| No PBKDF2 work-factor upgrade | Closed locally | Successful login rehashes below-config passwords; `test_p05_auth_roles.py::test_login_rehashes_weak_password_and_rejects_invalid_emails`. |
| Weak email validation | Closed locally | Conservative normalized-email validation rejects malformed addresses; same test asserts `invalid_email`. |
| Insecure defaults | Closed locally | `local_token_delivery=false` in config and `ops.yaml.example`; non-loopback binds force `Secure` cookies; `test_p05_auth_roles.py::test_non_loopback_bind_forces_secure_cookie`. |

## Verified controls

- PBKDF2-HMAC-SHA256 password hashing, random salt, constant-time digest comparison.
- Session and auth tokens stored as SHA-256 hashes, not plaintext.
- CSRF header required on state-changing Studio/auth routes.
- Session expiry cleanup and logout revocation.
- Login failure throttling/lockout and dummy hash for unknown emails.
- Role hierarchy and last-owner protection in member role changes.
- Workspace-scoped settings/onboarding/members/audit reads.
- Workspace-scoped file roots/edit/search, controls/actions/consent, reports/analytics, SSE,
  memory, routing decisions, and agent resume.
- Email verification tokens are opt-in (`local_token_delivery=false` default); recovery never
  returns tokens.
- Login rehashes outdated PBKDF2 work factors; malformed emails are rejected; member lists are
  admin-only; non-loopback binds force `Secure` cookies.
- Secret store keyring/encrypted-file design; no keys in repo/logs observed in audited code.
- Host/Origin validation and loopback default bind; non-loopback requires server password.

## Verification status

Not certified. Critical P05 findings and medium P06.2 findings are remediated locally and recorded
in `P04_P05_GATE.md` and `P06_GATE.md`. This review is code/test inspection, not a penetration
test or security certification. Residual limits (PostgreSQL unverified, no formal external IDOR
audit, unverified-email login policy) are recorded in `P06_GATE.md` and `docs/progress/KNOWN_ISSUES.md`.
