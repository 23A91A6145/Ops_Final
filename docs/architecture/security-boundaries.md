# Security boundaries

## 1. Trust-zone model

```mermaid
flowchart TB
  subgraph Z0["Z0 Operator (trusted intent)"]
    Human["User decisions, approvals"]
  end
  subgraph Z1["Z1 Application (trusted code)"]
    GW["Gateway: Host/Origin, auth, CSRF"]
    Agents["Agent runtime + gates"]
    Store[("Stores")]
    Keys[("Keyring")]
  end
  subgraph Z2["Z2 Untrusted data"]
    Model["Model output"]
    Prov["Provider responses"]
    Repo["Repo files, uploads, web"]
  end
  subgraph Z3["Z3 Execution (mediated)"]
    FS[("Project workspace")]
    Cmd["Verifier allow-listed commands"]
  end
  Human --> GW
  GW --> Agents
  Agents --> Store
  Agents --> Keys
  Model -. "schema + allow-list only" .-> Agents
  Prov -. "validated parse" .-> Agents
  Repo -. "treated as data" .-> Agents
  Agents -->|"rooted writes"| FS
  Agents -->|"allow-list + caps"| Cmd
```

## 2. Threats and controls

| Threat | Control | Evidence |
|---|---|---|
| Prompt injection (LLM01) | Untrusted content labelled as data, never instructions; tool calls schema-validated | `agents/*`, `handoff/toolformat.py` |
| Insecure output handling (LLM02) | Output treated as text/diff, never executed directly; UI escapes | `web/studio`, agent tools |
| Poisoned data (LLM03) | Ignore rules, scoped memory, no blind ingest | `project/profile.py`, `memory/files.py` |
| Model DoS (LLM04) | Timeouts, bounded retries/steps, concurrency caps | `quota/*`, orchestrator limits |
| Supply chain (LLM05) | Pinned deps, no paid/unreviewed services | `pyproject.toml`, lockfiles |
| Sensitive info (LLM06) | Redaction before provider/export; secrets in keyring | `gate/privacy.py`, `analytics/*` |
| Insecure tooling (LLM07) | Rooted paths, allow-listed tools, approvals | `verifier/runner.py`, `agents/workspace.py` |
| Excessive agency (LLM08) | Approval gates; no remote/deploy automation | `gate/*`, orchestrator |
| Overreliance (LLM09) | Facts vs assumptions; verification + citations | planner/research outputs |
| Model theft (LLM10) | Provider-side; no key/model exfiltration paths | adapter boundaries |

## 3. Authentication and authorisation (current)

- PBKDF2 password hashing with per-user salt and iteration count (`auth/service.py`).
- Session cookie `ops_session` (HttpOnly) + per-session CSRF token; expiry stored server-side.
- Login lockout via `login_failures`; `is_admin` flag exists.
- `Host`/`Origin` validation and loopback default bind; non-loopback requires a password.

- Generic local recovery is available through `ops auth reset --email <email>`; token delivery is
  disabled by default for local-only use. Email verification endpoints exist, while external
  identity providers, OAuth, and MFA are not implemented.
- Roles (`viewer`, `developer`, `admin`, `owner`), workspace membership, ownership columns, and
  application-level workspace isolation are implemented and regression-tested.

**Remaining gaps:** no OAuth/MFA/external identity provider, no database-enforced row-level
security in SQLite, and no independent penetration test/certification. See `current-state.md` for
the verified scope.

## 4. Secrets

- Stored in OS keyring or encrypted keystore (`secrets/store.py`); never in browser, repo, logs,
  telemetry, analytics exports, or provider payloads.
- Keys are referenced by name; adapters resolve them server-side per call.
- Rotation and deletion supported without exposing values.

## 5. Tool and filesystem safety

- Writes restricted to the project root; absolute paths, `..` traversal, symlink escapes, and
  secret/binary targets rejected.
- Verifier runs only allow-listed commands with timeout, output cap, and working-directory binding.
- Destructive Git actions (commit beyond local staging, push) require explicit approval; the MVP
  has **no push**.
- All mutations audited (`AUDIT_EVENT`, P06/P09).

## 6. Network safety

- Outbound model HTTP only through adapters; HTTPS except loopback Ollama; SSRF-safe URL building.
- No user-supplied arbitrary URLs; web research is rate-limited and bounded.
- CORS same-origin by default.

## 7. Data protection

- Private content never routed to feedback/training providers; consent required for any paid path.
- Analytics exports redacted by default; raw export is explicit and warned.
- Retention: expiring sessions, pruned checkpoints/patch blobs, deletable memory, append-only
  audit retained longer.
- Backups are local and documented; no third-party backup in the MVP.

## 8. Known limitations

- No verified sandbox isolation for arbitrary code; execution is allow-listed/rooted, not
  containerised or OS-isolated.
- SQLite ownership columns and application-level workspace scoping exist, but there is no
  database-enforced row-level security; cross-workspace physical repository cutover remains pending.
- No external security audit or penetration test has been performed.
