# Route parity checklist (P04)

The React app lives at `/next/` (Vite `base: "/next/"`, router `basename="/next"`) and is the primary
surface, with classic Studio retained at `/app/` while parity is reviewed (ADR-0002). The 2026-12-21
Phase 2 consolidation groups the shell into **Workspace** (`Home`, `Projects`, `Coding Workspace`,
`Sessions`, `Tasks`, `Agents`, `Workflows`), **AI Intelligence** (`Model Optimizer`, `Models`,
`Providers`, `Benchmarks`, `Research`), **Operations** (`Usage & Quotas`, `Activity`, `Memory`,
`Settings`, `Security`), and **Utilities** (`Planner`, `Extensions`, `Onboarding`). Legacy hashes
(`/mission`, `/session`, `/quota`, `/router`, `/insights`) redirect to `/tasks`, `/sessions`,
`/usage`, `/optimizer`, and `/activity`.

No route uses `ComingSoonPage`; every page is backed by existing local gateway endpoints. `/projects`
includes create/import, scoped overview, settings, archive/restore, and delete-with-file-preservation
confirmation; `/models` includes admin/owner provider-key save/remove and the model catalogue;
`/settings` includes server mode/cap/private-pattern/telemetry controls and workspace-scoped account
export; `/tasks` includes the persisted task board and run form. New Phase 2 surfaces:
`/workspace` embeds the coding workspace panel; `/agents` summarizes agent runs/events; `/providers`
runs admin/owner config checks and live model-list probes; `/benchmarks` aggregates measured Router
Lab comparisons; `/research` fetches allow-listed documentation with sanitized snippets and safety
boundaries; `/security` shows session, privacy/spend controls, admin-only members and audit events,
and hardening notes.

- **Legend:** `shell` = layout, navigation, theme, command palette; `classic` = working
  implementation today at `/app/#/<route>`.
- **Verified (2026-12-21):** authenticated headless Chrome a11y audit over all 20 routes at mobile
  and desktop widths (82 page/width combinations, 0 WCAG violations, 0 horizontal overflow) and a
  full Playwright smoke flow covering onboarding, workspace, tasks, provider checks, research, and
  the new route headings. Estimates and unverified native/VS Code surfaces are labelled in the UI.

| React route | Classic route | Status | React content | Remaining owner |
|---|---|---|---|---|
| `/` | `#/home` | Functional | Real-data dashboard: workspace/session summary, project/task/approval/quota stats, recent projects, provider health, optimizer summary, agent activity, usage, quick links, platform status | Optional live-provider data |
| `/projects` | n/a (React-only) | Functional | Workspace-scoped project create/import, list with archived toggle, scoped overview, settings update, archive/restore, delete confirmation preserving files | No classic Studio parity entry |
| `/workspace` | `#/session` (Workspace tab) | Functional (P10) | Workspace selector + Monaco file tree/search/edit/save/rollback, guarded terminal, Git status/diff/stage/commit, guarded Git approvals, clone/branch import | OS-level sandbox not supported |
| `/sessions` | `#/session` | Functional (P10) | Session workspace shell with task lookup, checkpoints, and workspace context | Ongoing session polish |
| `/tasks` | `#/mission` | Functional (P09) | Run form (task, project root, verify), persisted task board with "Load task", start/resume/cancel, pending approvals with note and approve/reject, plan, steps/diffs/verification, checkpoints, trace events | Ongoing mission polish |
| `/agents` | n/a (React-only) | Functional | Agent roster (Orchestrator/Researcher/Planner/Workspace) with dashboard-backed activity counts and event list | Live multi-agent runs need provider credentials |
| `/workflows` | `#/workflows` | Functional (P12) | Persisted workflow boards with tasks/citations/approval gates, planning-only release-readiness check, workspace-scoped delete/status updates | No deployment action by design |
| `/optimizer` | `#/router` | Functional (P08) | Measured same-task comparison, comparison history, circuit state, routing preview/execution (preferred model, policy, retries/fallback/switches), routing history, mock evaluation runner/history/per-case results; links to Benchmarks and Usage & Quotas | Live external benchmarks and live evaluations need credentials; live evaluation is rejected; mock/synthetic only |
| `/models` | `#/models` | Functional (P07) | Provider configuration/key status, admin/owner key save/remove (CSRF-protected, secret never echoed), catalogue and capability matrix | Live probes need credentials |
| `/providers` | n/a (React-only) | Functional | Provider cards, capability badges, admin/owner `Check config` (`/test`) and `Probe models` (`/probe`) using existing endpoints, non-admin restriction notes, secret-handling guidance | Live probes need credentials |
| `/benchmarks` | n/a (React-only) | Functional | Aggregated measured Router Lab comparisons: model summary table (runs/ok/blocked/failed, avg latency, tokens, cost) and recent comparisons | Synthetic/replay data only until live runs |
| `/research` | n/a (React-only) | Functional | Query + documentation URL form posting to `/v1/ops/research`, validation, sanitized snippets, blocked URLs, removed-line stats, safety boundary | Allow-list/live external docs depend on backend configuration |
| `/usage` | `#/quota` | Functional (P08) | Tracked limits, resets, labelled forecasts, cap and mode summary from dashboard; links to Model Optimizer | Live-provider header validation |
| `/activity` | `#/insights` | Functional (P12) | 7/30/90-day redacted analytics, success/switch/quota/calibration tables, savings estimate with method label, ETA accuracy, export preview gated by `telemetry_opt_in` with CSRF-protected update | Provider-backed savings/calibration need live data |
| `/memory` | `#/memory` | Functional (P11) | Per-user/project entries, trust labels, add/delete, retention/index stats, scoped FTS5 search, optional embedding build/search, clear/session-memory controls | Live embedding quality unverified |
| `/settings` | `#/settings` | Functional | Theme/accent/density/motion; server mode/daily cap/private patterns/telemetry save; workspace-scoped account export download | Full classic member/account/audit depth lives in `/onboarding` and `/security` |
| `/security` | n/a (React-only) | Functional | Session/account summary, privacy & spend controls from settings/dashboard, admin/owner member directory and audit log, hardening notes | External pentest/MFA/OAuth/RLS not supported |
| `/planner` | `#/planner` | Functional (P09) | Deadline plan form with validated ISO deadline, schedule, labelled estimates, risks, options, paid boundary from `/v1/ops/plan` | Estimates are not guarantees |
| `/extensions` | `#/extensions` | Functional | Connection details, copyable config examples, bundled VS Code/Desktop sources, copyable safety rules, planned surfaces labelled `planned` | VS Code webview run and Tauri native build unverified |
| `/onboarding` | `#/onboarding` | Implemented (P05) | Sign-in/signup, recovery/reset, verification, members/roles, audit, account delete, password guidance | Ongoing polish |
| any other path | n/a | Not found | 404 page links back home | n/a |

## Shell parity in P04 (status)

- Sidebar groups consolidated in Phase 2: Workspace, AI Intelligence, Operations, Utilities; collapsed rail and mobile drawer share the same route groups.
- Theme cycling, accent selection, density, and reduced motion persist in `localStorage`
  (`ops.theme`, `ops.accent`, `ops.density`, `ops.motion`).
- Command palette (`Ctrl/⌘ K`) navigates every React route and changes theme/accent/density.
- Skip link targets `#main`; mobile navigation is a labelled dialog; Monaco is lazy-loaded and does
  not block first paint.
- Monaco workers are bundled locally (no CDN); TypeScript/JSON workers are registered.
- **P04 closure:** breadcrumbs, notifications/toasts, user menu, and resizable persisted rail/editor are present and covered by P04 gate tests; later-stage routes are now service-backed, and classic Studio remains the fallback pending full parity review (ADR-0002).

## Check command

```bash
npm run build:web
npm run test:a11y   # writes build/a11y/report.json
```

The checker starts a temporary gateway (default 127.0.0.1:4320) with a mock provider and local auth,
a Vite preview at 127.0.0.1:4319, signs up an owner and completes onboarding via the same browser
session, injects the local `axe-core` bundle, audits each authenticated route at four widths, and
also checks the command palette and mobile navigation drawer. CI runs it after the production build.
