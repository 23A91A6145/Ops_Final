# PART 08 — Day 8: Web Application (Studio)

## 0. Snapshot
- **Goal:** a real product UI: onboarding, accounts, dashboard with live status, task submission with uploads, plan view, provider/key manager, settings, savings reports.
- **You will have:** web app served by the gateway, auth, onboarding wizard, live panel (SSE/WebSocket), task page, providers page, analytics page, accessible and mobile-friendly layout.
- **Experience:** design polish matters for first impressions and for funding conversations. Keep UI simple, fast and honest (label estimates).
- **Business track:** screenshots for the pitch deck and docs site. Capture them today at 1440 px and mobile width.

## 1. Your inputs (`inputs/day08_inputs.md`)
| Input | Where | How | When |
|---|---|---|---|
| Brand | team | colours, logo text mark, fonts (system fonts OK) | 08:30 |
| Screen list | you | the 6 screens + any extras | 08:30 |
| Copy | you | 10 short UI texts: tagline, empty states, error messages | 09:00 |
| 3 user stories | you | "As a student I want..." | 09:00 |

## 2. Tech choice (default)
Frontend: **Svelte or React + Vite**, TypeScript, Tailwind or plain CSS; static build served by FastAPI at `/app`. Keep bundle small. If time is short, use plain HTML + small JS modules for v0.1 (acceptable).

## 3. Tasks

### T-8.1 App shell, routing, API client
```
Create web/studio (Vite + TypeScript). Pages: /onboarding, /dashboard, /tasks, /tasks/:id,
/providers, /plan, /reports, /settings. Typed API client generated from the gateway's
OpenAPI. Global error boundary. Dark/light theme using CSS variables. Accessibility: focus
states, aria labels, keyboard navigation. No external CDNs; bundle fonts locally.
```

### T-8.2 Local accounts and sessions
```
Implement gateway auth: POST /v1/ops/auth/signup|login|logout; argon2/bcrypt hashing;
secure httpOnly cookies; CSRF token; login rate limit and lockout; password reset via
local CLI only in v0.1 (no email server). Optional email verification stub behind a flag.
First-run: create admin user in onboarding. Tests for brute force and CSRF.
```

### T-8.3 Onboarding wizard
Steps: (1) choose mode free-only/ask-before-paid, (2) add provider keys (stored via keyring, never shown again), (3) pull Ollama model if wanted, (4) connect your agent (copy `opencode.json` snippet; Cline/Continue/Aider instructions), (5) run a 60-second self-test (forced limit demo with mock), (6) done.

### T-8.4 Dashboard live panel
Shows: current model + why, quota bars with next reset, ETA p50/p90 + confidence, step progress, alerts (limit near, switched, escalated, deadline at risk), last 20 decisions, buttons pin/pause/resume/force-switch/approve-paid. Use SSE `/v1/ops/events` with polling fallback.

### T-8.5 Task page with uploads
Drag-and-drop upload (shows manifest and skipped files with reasons), task text, deadline picker, privacy toggle, mode, "Plan" button (calls planner), "Run" button, live log, artifacts and diff viewer, copy-to-agent button (puts task and `ops/auto` instructions to clipboard).

### T-8.6 Providers and keys page
List providers with status (ok/limited/down), models, limits with `verified_on`, "trains on prompts" badge, test button, key set/replace/delete (masked), enable/disable, free/paid tags.

### T-8.7 Reports and Data Hub view
Savings report, success-rate by task_type x model, forecast chart, calibration chart, provenance table from Data Hub with stale warnings.

### T-8.8 Quality pass
Lighthouse (performance/accessibility) on dashboard; Playwright e2e: onboarding → add mock provider → submit task → see decision log. Fix top 5 issues.

## 4. Acceptance
- [ ] New user completes onboarding and a mock task in under 5 minutes
- [ ] Live panel updates while a task runs; buttons change behaviour
- [ ] Upload shows manifest and rejects hostile files with clear messages
- [ ] Keys never appear in the UI after saving or in network logs
- [ ] Playwright e2e green in CI; Lighthouse accessibility >= 90

## 5. Time budget
Shell 1.5h · auth 1.5h · onboarding 1h · dashboard 1.5h · task page 1.5h · providers/reports 1h · tests/quality 1h · ritual 0.5h.

## 6. Cut rules and risks
- Cut order: reports charts → Data Hub view → light theme → diff viewer (link to git instead).
- Never cut: onboarding, dashboard live panel, key safety, auth basics.
- Risk: UI time sink. Timebox each page to 45 minutes; use a ready component set if allowed by licence.

## 7. Handoff to Day 9
Fill `inputs/day09_inputs.md`: target OS for desktop testing, VS Code version, preferred shortcuts, tray/menu preferences.
