# Security policy

Ops is a local control layer for AI coding agents. It runs on `127.0.0.1` by default and never
needs a hosted service.

## Supported versions

| Version | Supported |
|---|---|
| `0.1.x` (development) | Best effort |
| Older | No |

The project is pre-1.0. Security fixes land on the latest development line.

## Reporting a vulnerability

- **Do not open a public issue for a vulnerability.**
- Use the repository's private security advisory feature (GitHub → Security → Advisories), or
  contact the maintainers through the private channel listed in the repository profile.
- Include a minimal reproduction, affected version/commit, impact, and any suggested fix.
- Do not include real provider keys, customer data, or third-party personal data.

We aim to acknowledge a report within 7 days and to agree a disclosure timeline. There is no
bug bounty and no guaranteed response time.

## Scope

In scope:

- Authentication/session and CSRF handling in Studio and the control API.
- Provider URL validation (SSRF), verifier path confinement and command allow-listing.
- Secret handling (keys never logged, returned, or stored in the repo).
- Request-body limits, security headers, and analytics redaction.
- Remote-bind password gate.

Out of scope, or explicitly limited:

- Third-party provider behaviour, terms, and availability.
- Vulnerabilities in dependencies (report upstream; we track them with `pip-audit`).
- Denial of service from a local user who already controls the machine.
- The current build has **not** had an external penetration test or a formal audit.

## Security design

- Bind to loopback by default; non-loopback binds require `server.password`. When a password is configured it is enforced regardless of bind host, and proxied/non-loopback requests without one are rejected.
- Validate `Host` and `Origin`; unknown hosts and cross-origin browser requests are rejected.
  Add reverse-proxy names through `server.allowed_hosts`.
- After the first local account exists, sensitive management routes require a session and
  mutating routes require the CSRF header. Read-only status/decision/plan routes stay available
  for local agent clients.
- Provider keys use the OS keyring first, then an encrypted fallback file.
- Verifier executes only configured checks through `verifier/runner.py` with a timeout and
  allow-list; it never uses a shell and never runs commands from uploaded files.
- Uploaded files, repository text, and tool output are treated as untrusted data.
- Private mode fails closed when no local model is available.

Read `docs/LIMITATIONS.md` and `docs/guides/privacy.md` before exposing the gateway.
