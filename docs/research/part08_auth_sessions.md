# PART_08 local auth, sessions, and CSRF research

Date: 2026-12-02. Scope: local accounts, password hashing, session cookies, CSRF, brute-force lockout, and password reset. Offline/mock-only.

## Verified sources

| Topic | URL | Use |
|---|---|---|
| OWASP password storage | https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html | PBKDF2-HMAC-SHA256 work factor and per-user salt. |
| OWASP session management | https://cheatsheetseries.owasp.org/cheatsheets/Session_Management_Cheat_Sheet.html | Random tokens, server-side expiry, logout invalidation. |
| OWASP CSRF prevention | https://cheatsheetseries.owasp.org/cheatsheets/Cross-Site_Request_Forgery_Prevention_Cheat_Sheet.html | Synchronizer token and SameSite defence in depth. |
| OWASP authentication | https://cheatsheetseries.owasp.org/cheatsheets/Authentication_Cheat_Sheet.html | Generic errors, lockout, and password policy guidance. |
| MDN: `Set-Cookie` | https://developer.mozilla.org/en-US/docs/Web/HTTP/Headers/Set-Cookie | HttpOnly, Secure, SameSite, path, and max-age. |
| Python `hashlib.pbkdf2_hmac` | https://docs.python.org/3.12/library/hashlib.html#hashlib.pbkdf2_hmac | Password and token derivation. |
| Python `hmac.compare_digest` | https://docs.python.org/3.12/library/hmac.html#hmac.compare_digest | Constant-time comparisons. |
| SQLite WAL | https://www.sqlite.org/wal.html | Local concurrent reads/writes and crash recovery. |
| NIST SP 800-63B | https://pages.nist.gov/800-63-3/sp800-63b.html | Memorised-secret length and throttling background. |

Local anchors: `src/ops/auth/service.py`; `src/ops/gateway/studio.py`; `src/ops/config.py`; `src/ops/cli/main.py`; `tests/unit/test_part08_auth.py`; `tests/unit/test_part08_studio.py`.

## Threat model

The gateway is loopback-first and single-user by default, but the browser is still a hostile input surface:

1. Another local process or web page tries to drive the gateway without the user.
2. A malicious page in the same browser attempts cross-site requests against `127.0.0.1:8787`.
3. An attacker with the auth database tries to recover passwords or replay session tokens.
4. An attacker guesses passwords or enumerates accounts.
5. A user loses the password and has no email reset path.

Non-goals in v0.1: multi-tenant authorisation, email verification, SSO, OAuth, and remote access. `secure_cookies` must be enabled behind TLS; loopback HTTP keeps it off by default.

## Password storage

- PBKDF2-HMAC-SHA256 with a random 16-byte per-user salt.
- Default 600,000 iterations, configurable with a 1,000 minimum. Tests use 1,000 for speed.
- Passwords are never stored, logged, returned, or written to the settings table.
- Minimum length defaults to 10 characters. No composition rules are imposed.
- Unknown emails still run a dummy PBKDF2 operation against a fixed salt before returning the generic `invalid_credentials` error, reducing timing differences.
- Success and failure comparisons use `hmac.compare_digest`.

PBKDF2 was selected because it is in the Python standard library and the project forbids new dependencies without a stated reason. Argon2id would be a reasonable future upgrade if a dependency is approved.

## Sessions

A login or signup creates a 32-byte URL-safe token and 24-byte CSRF token. Only `sha256(token)` is stored in SQLite. The raw token lives in an HttpOnly cookie named `ops_session`; it is never stored in JavaScript-accessible storage.

Cookie attributes: `HttpOnly`, `SameSite=Lax`, `Path=/`, `Max-Age` matching the 12-hour default TTL, and `Secure` only when configured. Expired sessions are deleted on lookup and on new session creation. Logout revokes the token row and deletes the cookie. A password reset deletes every session for that user.

SQLite runs in WAL mode. The `sessions` table has a user index and an expiry index; `login_failures` is keyed by normalised email; `meta` stores onboarding and UI settings as JSON without secrets.

## CSRF

The session GET returns the CSRF token. Every mutating Studio/auth request must send it in `X-Ops-CSRF`; the server compares it in constant time. Logout also requires it. The token is not placed in a readable cookie, so a cross-site form post cannot obtain it, and the JSON content type is required by the API.

SameSite=Lax is defence in depth, not the primary control. GET endpoints are read-only except the SSE stream. The API does not accept form-encoded bodies.

## Brute force and lockout

Failures are tracked per normalised email with a 15-minute window. After 5 failures (configurable), the account is locked for 15 minutes and returns HTTP `423` with code `locked`. A successful login clears the failure row. Unknown emails return the same 401 as a wrong password to reduce account enumeration.

The lockout record is committed even though the authentication call raises; this was a real bug found by the PART_08 lockout test. Without that commit, the transaction rolled back and failures never accumulated.

Lockout is per process/database, not distributed. It is adequate for a local single-user gateway and not a substitute for an edge rate limiter.

## First-run admin and reset

The first signup succeeds only when the user table is empty; it creates an admin and returns a session. Later signups return `setup_already_completed`. This makes first-run behaviour deterministic without a separate installer.

Password reset is local-only:

```bash
ops auth status
ops auth reset --email admin@localhost
```

`reset` prompts twice with `getpass`, then creates the account if missing or replaces the password, revokes sessions, clears lockout, and marks the account admin. It accepts `--password` for scripted recovery, but the prompt is the default so the secret does not enter shell history. There is no email server in v0.1.

## Verified tests

- Duplicate and weak-password rejection.
- Email normalisation and successful authentication.
- Session resolve, CSRF match/mismatch, expiry, and reset revocation.
- Lockout after the configured number of failures and recovery after the lockout window.
- Signup-only-once, login/logout, missing-CSRF rejection, and auth-disabled API access.
- Production-style gateway tests use short PBKDF2 iterations and temporary storage.

## UNKNOWN / open decisions

- Real remote-access hardening (TLS termination, reverse-proxy trust, HSTS) is out of scope for loopback v0.1.
- Argon2id remains a possible future upgrade; no dependency was added.
- Multi-user roles beyond `is_admin` are not implemented.
- Email verification and account recovery are stubs/absent by design.
- Browser cookie behaviour under unusual privacy settings was not tested in a real browser harness.
