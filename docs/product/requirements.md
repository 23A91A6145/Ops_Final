# Requirements (P01)

Keywords: **MUST** (release-blocking for the stated stage), **SHOULD**, **MAY**. IDs are stable
for traceability. Stage references map to the P-numbered plan.

## 1. Functional requirements

### AUTH — Identity and access

- **FR-AUTH-01 (MUST):** First-run signup creates exactly one local admin; later signups are
  rejected with a generic message.
- **FR-AUTH-02 (MUST):** Passwords are hashed with a memory-hard KDF and never stored or logged
  in plaintext.
- **FR-AUTH-03 (MUST):** Sessions use an HttpOnly cookie; state-changing requests require CSRF.
- **FR-AUTH-04 (MUST):** Repeated failed logins are throttled and locked out for a window.
- **FR-AUTH-05 (MUST):** Sign-out revokes the session and stops real-time streams.
- **FR-AUTH-06 (SHOULD, P05):** Email verification and password recovery with single-use,
  expiring tokens.
- **FR-AUTH-07 (SHOULD, P05):** Roles (`owner`, `admin`, `developer`, `viewer`) enforced
  server-side; workspace isolation.
- **FR-AUTH-08 (SHOULD, P05):** Account deletion with confirmation and audit.

### PROJ — Projects and workspaces

- **FR-PROJ-01 (MUST, P06):** A Project has an id, name, root path, owner, and timestamps.
- **FR-PROJ-02 (MUST, P10):** Opening a project validates the root, detects language/framework
  hints, and respects ignore files.
- **FR-PROJ-03 (SHOULD, P10):** Import an existing Git repository with branch selection.
- **FR-PROJ-04 (MUST, P06):** Data is scoped to a workspace so one workspace cannot read another.

### PROVIDER — Model providers

- **FR-PROV-01 (MUST):** Providers are configured before they appear; no invented providers.
- **FR-PROV-02 (MUST):** Credentials live in the OS keyring or encrypted local store; API
  responses expose only presence, never the value.
- **FR-PROV-03 (MUST):** Capability flags (chat, stream, tools, structured output, embeddings,
  model discovery, health) are explicit per provider/model.
- **FR-PROV-04 (MUST):** Unsupported operations fail with a clear error, never a silent fallback.
- **FR-PROV-05 (MUST):** Provider errors (401, 429, timeout, quota, invalid model) map to
  consistent, non-secret error shapes.
- **FR-PROV-06 (SHOULD):** Health/connection check distinguishes config validation from a real
  network probe.

### ROUTE — Routing, quota, cost, privacy

- **FR-ROUTE-01 (MUST):** Routing considers capability, availability, quota, deadline, privacy,
  consent, and user preference.
- **FR-ROUTE-02 (MUST):** Every decision produces an explain record (candidates, exclusions,
  chosen model, reasons).
- **FR-ROUTE-03 (MUST):** Paid calls require explicit consent and respect the daily cap; zero cap
  means no paid spend.
- **FR-ROUTE-04 (MUST):** Private-pattern tasks are never routed to feedback/paid providers.
- **FR-ROUTE-05 (MUST):** Retries are bounded with backoff and honor retry-after.
- **FR-ROUTE-06 (MUST):** Quota/ETA values are labelled as estimates; unknown stays unknown.
- **FR-ROUTE-07 (SHOULD, P08):** Router Lab compares models on the same task with recorded
  evidence.

### AGENT — Coding agent

- **FR-AGENT-01 (MUST):** A run has a typed state, run id, task id, and checkpoints.
- **FR-AGENT-02 (MUST):** Agents receive only the tools/context their role requires.
- **FR-AGENT-03 (MUST):** Model output and tool output are untrusted data; they cannot grant
  permissions or bypass gates.
- **FR-AGENT-04 (MUST):** Runs support streaming events, cancellation, timeouts, and bounded
  retries.
- **FR-AGENT-05 (MUST):** High-risk changes require review/approval before applying.
- **FR-AGENT-06 (MUST):** A complete execution trace is retained (steps, decisions, diffs,
  verification).

### WORK — Workspace tools

- **FR-WORK-01 (MUST):** File operations are rooted; traversal, absolute paths, binary/secrets
  writes are rejected.
- **FR-WORK-02 (MUST):** Writes are atomic, size-capped, and produce a unified diff.
- **FR-WORK-03 (MUST):** Command execution uses an allow-list, timeout, output cap, and audit.
- **FR-WORK-04 (SHOULD, P10):** Monaco-based editor with tabs, search, diagnostics, and diff view.
- **FR-WORK-05 (SHOULD, P10):** Git status/diff/stage/commit; destructive/remote operations
  require approval.
- **FR-WORK-06 (SHOULD, P10):** Rollback of an applied change with audit.

### MEM — Memory and context

- **FR-MEM-01 (MUST):** Context building respects a token budget and prioritises relevant files.
- **FR-MEM-02 (MUST):** Persistent memory is per-user and per-project, inspectable and deletable.
- **FR-MEM-03 (MUST):** Ignore rules and user exclusions are respected; no blind embedding of
  every file.
- **FR-MEM-04 (MUST):** Secrets are redacted before storage/export.
- **FR-MEM-05 (SHOULD):** Defenses against memory poisoning are tested.

### SDLC — Workflows

- **FR-SDLC-01 (SHOULD, P12):** Requirements → research → plan → implement → test → review →
  document → release-prep, with approval gates.
- **FR-SDLC-02 (SHOULD):** Research uses user-approved sources and cites references.
- **FR-SDLC-03 (MUST):** Deployment is planning/config-check only unless explicitly approved;
  never auto-publish.
- **FR-SDLC-04 (MUST):** Verified facts are distinguished from generated assumptions.

### UI — Surfaces

- **FR-UI-01 (MUST):** Dark high-contrast Obsidian is the default theme; themes persist.
- **FR-UI-02 (MUST):** Every route has loading, empty, and error states.
- **FR-UI-03 (MUST):** Keyboard access for primary flows; visible focus; command palette.
- **FR-UI-04 (MUST):** No horizontal overflow at supported widths; reduced-motion supported.
- **FR-UI-05 (MUST, P03/P04):** React app coexists with Studio and reaches parity before cutover.
- **FR-UI-06 (MUST):** UI never shows fake data as real; fixtures are labelled.

### RELEASE — Packaging

- **FR-REL-01 (MUST):** Version numbers align across surfaces at release.
- **FR-REL-02 (MUST):** Clean install, migrations, backup/restore, and smoke test are verified.
- **FR-REL-03 (MUST):** Checksums and release notes are published with artifacts.
- **FR-REL-04 (MUST):** Known limitations are published with the release candidate.

## 2. Non-functional requirements

### Security

- **NFR-SEC-01:** Loopback bind by default; non-loopback requires a server password.
- **NFR-SEC-02:** Validate `Host`/`Origin`; reject cross-origin mutations.
- **NFR-SEC-03:** No secrets in repo, logs, telemetry, or exports.
- **NFR-SEC-04:** Threat model covers prompt injection, tool misuse, SSRF, path traversal, and
  cross-user exposure.
- **NFR-SEC-05:** No claim of sandbox security without a verified isolation boundary.

### Privacy

- **NFR-PRIV-01:** Prompts are not written to the decision log.
- **NFR-PRIV-02:** Private content stays local by default.
- **NFR-PRIV-03:** Analytics exports are opt-in, redacted, and previewable.

### Reliability

- **NFR-REL-01:** Bounded retries/timeouts; no infinite loops.
- **NFR-REL-02:** Runs are resumable from checkpoints.
- **NFR-REL-03:** Fail closed on unknown provider/capability/quota.

### Performance

- **NFR-PERF-01:** Studio remains interactive at 1s live updates without full repaints.
- **NFR-PERF-02:** Context/index operations respect size and time budgets.
- **NFR-PERF-03:** No unbounded memory growth from event or log buffers.

### Accessibility

- **NFR-A11Y-01:** One page `h1`, ordered headings, labelled controls.
- **NFR-A11Y-02:** Keyboard-operable critical paths; focus visible.
- **NFR-A11Y-03:** Contrast meets WCAG AA for text in the default theme.
- **NFR-A11Y-04:** Reduced-motion honored.

### Observability

- **NFR-OBS-01:** Structured logs with secret redaction.
- **NFR-OBS-02:** Health endpoints and version info.
- **NFR-OBS-03:** Routing/agent traces are inspectable.

### Portability and budget

- **NFR-PORT-01:** Linux first; desktop build depends on documented system libraries.
- **NFR-PORT-02:** SQLite for local dev; PostgreSQL as the documented production target.
- **NFR-BUDGET-01:** MVP runs at ₹0 with mock/Ollama/free providers.
- **NFR-BUDGET-02:** No dependency added without justification.

## 3. Traceability

| Requirement group | Stories | Stages |
|---|---|---|
| AUTH | US-AUTH-* | P05 |
| PROJ | US-WORK-07, US-UI-06 | P06, P10 |
| PROVIDER | US-PROV-* | P07 |
| ROUTE | US-ROUTE-* | P08 |
| AGENT | US-AGENT-* | P09 |
| WORK | US-WORK-* | P10 |
| MEM | US-MEM-* | P11 |
| SDLC | FR-SDLC-* | P12 |
| UI | US-UI-* | P03, P04 |
| QA/RELEASE | US-QA-* | P13, P14 |
