# MVP scope (P01)

## 1. MVP statement

A **self-hosted, single-operator** OPS Studio that completes a coding task under explicit quota,
privacy, and cost constraints, with reviewable diffs and verification — using free, local, or mock
providers at **₹0**.

## 2. In scope

### Identity
- First-run local admin, login/logout, session + CSRF, throttling.

### Providers
- Mock, Ollama/local, and OpenAI-compatible providers.
- Model discovery, enable/disable, config check, secret storage, capability flags.

### Routing and planning
- Quota tracking and forecast, deadline plan, adaptive route, explain records.
- Paid consent gate (default cap 0), private-path gate.
- Free/local first; no silent paid switch.

### Agent and workspace
- Plan → edit → review → verify coding loop.
- Checkpoints, streaming events, cancel/resume.
- Rooted file tools, atomic writes, diffs.
- Allow-listed verification commands.

### Surfaces
- Existing vanilla Studio: Home, Mission, Session, Quota, Models, Router, Planner, Insights,
  Extensions, Settings, Onboarding, Auth, command palette, help.
- New React app added in parallel at `apps/web`; mounted at `/next` until parity.
- CLI, VS Code extension, Tauri shell (best-effort), PWA.

### Quality and docs
- Backend, Studio, and VS Code tests.
- Docs site build and preflight.
- Known limitations documented.

## 3. Out of scope (MVP)

- Payments, billing, subscriptions.
- Multi-tenant SaaS; organizations/workspaces/roles (P05/P06 target, not MVP).
- PostgreSQL production deploy (documented target; SQLite for MVP).
- Git clone/commit UI and interactive terminal (P10 target).
- Monaco editor (P10 target).
- Automatic deployment/publishing.
- Email verification, OAuth, MFA, account deletion (P05 target).
- Model training/fine-tuning, marketplace, native mobile apps.
- Benchmark superiority claims.

See [`exclusions.md`](exclusions.md).

## 4. MVP user-visible demo (acceptance script)

1. Start `ops serve --mock`; open `/app`; create the admin; complete onboarding with mock.
2. Connect Ollama if available; verify the model list.
3. Create a task in a sample project with a deadline and verify enabled.
4. Watch plan → steps → diffs → review → verification.
5. Inspect the explain record and quota forecast.
6. Switch theme to Obsidian (default), toggle effects, reload to confirm persistence.
7. Sign out and back in; confirm no live-refresh errors.
8. Build an export preview (telemetry opt-in) and confirm redaction.
9. Open `/next` (after P03/P04) and confirm route parity plan.

## 5. Success criteria

- The demo completes on a clean machine with documented commands.
- No paid request without consent; private content never routed to feedback providers.
- Verification reports **skipped** when unconfigured, never "passed".
- All test suites and the docs build pass.
- Limitations and unknowns are published.

## 6. Constraints and assumptions

- ₹0 budget: free tiers, local models, mock providers; no paid cloud infrastructure.
- Single trusted operator on loopback or a trusted LAN.
- Rate-limited development model: small tasks, progress notes, no full-repo rereads.
- Linux primary; Windows/macOS desktop packaging is later.
- Any real-provider claim requires a live test in the target environment.
