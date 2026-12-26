# Changelog

All notable changes to Ops are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses a `0.x`
development version until the first stable release.

## [Unreleased]

### Added

- Advanced Studio SPA: design-token system with six high-contrast themes (dark by default),
  five accents, density, ambient-effects, and reduced-motion preferences, inline SVG icon set,
  and reusable UI primitives.
- Studio views for Home, Mission Control, Session (plan/changes/proof/decisions/quota),
  Quota Map, Models & Providers, Router Lab, Deadline Planner, Insights, Extensions,
  Settings, Onboarding, Auth, command palette, and help.
- Deep-linkable Studio routes via `#/<route>` with `popstate`/`hashchange` support.
- Studio accessibility pass: one `sr-only` page `h1`, ordered section headings, labelled
  composer/task inputs, and level-aware empty states.
- Studio render tests covering every route (full and empty data), onboarding steps, auth,
  overlays, and fallbacks; CI now runs all `web/studio/tests/*.test.js`.
- Agentic coding loop: `CodingStepRunner` turns model JSON into guarded workspace actions
  (list/read/search/write/replace), requires `write_files`, and reports diffs plus touched files.
- Guarded `Workspace` tools reject traversal, absolute paths, secrets, and binary writes, and
  apply atomic, size-limited edits inside the project root.
- Studio workbench: **Files** inspector tab for browsing, opening, editing, and saving workspace
  files; composer and session attachments (text, capped) plus browser voice input with a text
  fallback; the gateway URL in snippets now follows the current origin.
- Authenticated workspace API (`/v1/ops/workspace/tree|file|root|search`); writes and searches
  require the session cookie and CSRF token.
- Static docs and download site generated with the standard library and deployed to GitHub
  Pages by `.github/workflows/docs.yml`.
- Preprint draft (`paper/ops.md`) with a submission checklist and `[CITE]` markers.
- Business package: pitch deck, one-pager, data room, outreach list, and 30/60/90 plan.
- Release metadata: `SECURITY.md`, `CONTRIBUTING.md`, `CODE_OF_CONDUCT.md`, `CITATION.cff`,
  `.zenodo.json`, and `THIRD_PARTY_NOTICES.md`.
- Guide pages for quickstart, routing, deadline planning, privacy, free-vs-paid, troubleshooting,
  API reference, and research.
- Master post-launch action plan (`docs/ACTION_PLAN.md`), provider onboarding, operator runbook,
  release checklist, support, FAQ, and glossary pages.
- `scripts/preflight.py` environment readiness report (stdlib only, never prints secret values).
- GitHub issue templates, pull-request template, and Dependabot configuration.
- Docs builder now copies linked images/SVG figures and normalises underscore links.
- Production guide, systemd unit, environment example, and deployment notes for single-node
  self-hosting.
- Gateway `Host`/`Origin` validation via `server.allowed_hosts`; sensitive `/v1/ops/*` routes
  require a local session, and mutations require the CSRF header after first-account setup.
- `ops.yaml`, `limits.yaml`, and `provider_training.yaml` are gitignored so local secrets and
  operator overrides are not committed by default.
- Source archives now include docs, deployment examples, and config examples; CI installs the
  source archive and runs a mock gateway + Studio smoke test.
- The desktop sidecar bundles Studio/Data Hub resources, and Studio deep links use hash routes.
- The docs site builder fails on broken or escaping local links.
- End-to-end acceptance guide (`docs/guides/full-acceptance.md`) covering mock, local Ollama,
  hosted provider add/connect/prove, coding clients, desktop/VS Code/PWA, production, and release.

### Fixed

- Studio planner feedback now shows a human summary (feasible/at-risk plus confidence) instead of
  dumping raw epoch values from the plan payload into the toast.
- A pending live-refresh timer could fire just after sign-out and request the dashboard with no
  session (a 401). Signing out now clears the timer and the refresh callback refuses to run when
  the user is signed out.
- The command-palette theme hint now lists the new high-contrast **Obsidian** default first.
- Removed redundant `goto` actions in favour of plain `data-route` navigation, and labelled the
  hidden attachment file inputs for assistive tech.
- Studio no longer blinks or flickers while idle. The live SSE snapshot (every second) used to
  trigger a full shell repaint plus the 340 ms `view-in` transition. Live updates now patch only
  the status bar unless a meaningful data change occurs; the page transition runs only on real
  route changes. Status/countdown data still refreshes live, and drafts/focus are left alone.
- Studio auth clicks no longer get hijacked by the active-route marker. The root `<html>` element
  used `data-route`, so clicking a field or the submit button was treated as navigation, re-rendered
  the auth view, cleared the fields, and suppressed `submit`. The marker is now `data-active-route`
  and the delegated click handler ignores the document element.
- Studio auth flow: the first-run form states the 10-character minimum, adds a password
  reveal toggle, keeps the entered email after a validation error, blocks double submits, and
  switches to sign-in if an account already exists. Signing in starts the live event stream and
  onboarding completion syncs the URL, so live updates work without a reload.
- Studio session handling: signing out now stops the event stream, clears per-account data and
  resets `#/home`; an expired session (401 from any non-auth endpoint) drops back to the auth
  screen instead of leaving a broken shell, and the signed-in rail exposes a global sign-out.
- Unknown or foreign hashes such as `#/docs` normalise back to the active route instead of
  leaving the URL and the visible view out of sync.
- The Studio service worker is now registered and uses network-first caching for the app shell,
  so updates are picked up on the next load while a cached shell remains as an offline fallback.
- Composer, session, planner, and workspace drafts survive live refreshes and attach/save
  renders; attaching files no longer wipes an in-progress task, and scroll position is kept
  across re-renders.
- Insights only offers "Build preview" when telemetry opt-in is enabled; otherwise it offers the
  opt-in action, so the export button no longer returns a 409.
- Agent verification no longer blocks a run because the project has no test command. Project
  detection stops inventing `echo 'no test command inferred'`, and verification reports
  `skipped: true` / **not configured** for unconfigured projects while still failing real checks.
- Studio, operator-runbook, and final-conclusion docs now match the shipped routes and include a
  repeatable acceptance process for auth, sessions, workspace, verification, and export.
- Studio relative timestamps return `unknown` for unparseable dates instead of a giant
  day count.
- Planner accepts `deadline_epoch` in both seconds and milliseconds.
- PART_11 report figure links are relative to the report location instead of a hardcoded
  `../analysis/` path.
- Agent planning resolves virtual model tiers (`strong`, `mid`, …) to the first configured model
  for real providers instead of sending the tier name to the provider.
- Provider requests honour a configurable `timeout_seconds`, so slow local models are not cut
  off by the generic 30-second read timeout.
- Single-provider setups no longer produce a false high-severity "reviewer matches author"
  finding; the reviewer still runs but is labelled non-independent.
- CLI commands close provider clients without a Python 3.14 "Event loop is closed" traceback
  after the command output.
- `ops status` reflects the recorded `--mock` mode of a running service.
- Enabling a provider that is absent from a custom `ops.yaml` (for example `mock`) now seeds it
  from the default template instead of failing with a missing `base_url`.
- Providers with no configured model no longer advertise a fake `unknown` capability, and agent
  targets fall back to the fetched catalogue (local/embedding models excluded) instead of failing.
- `ops smoke` without `--model` now asks the provider for a model and exits cleanly on provider
  errors instead of raising an event-loop traceback.
- Studio provider rows show whether a key is required and separate the local **Check** action from
  a real `ops smoke` request.

### Known issues

- The evaluation is **synthetic** and records an honest **no-win** result; it must not be cited
  as a benchmark result. See `docs/LIMITATIONS.md`.
- No live provider comparison, real trial users, demo recording, or DOI has been produced yet.
- Windows/macOS artifacts and native Tauri/mobile runs remain experimental.
- A blocked agent run keeps the diff already applied so it can be inspected; automatic rollback is
  not implemented yet. Use the checkpoint diff and version control before continuing.

## [0.1.0.dev1] - 2026-12-02

### Added

- Local OpenAI-compatible gateway with virtual models `auto`, `private`, `cheap`, and `fast`.
- Provider adapters (mock, Ollama, OpenRouter, Groq, Gemini, and a generic OpenAI-compatible
  path) with keyring-backed secrets.
- Quota tracker with sourced limits and reset windows; Data Hub catalogue, limits, benchmarks,
  and provenance.
- Router with hard constraints, scoring, bandit exploration, cascade, verifier-backed learning,
  and explain records.
- Multi-step agents with checkpoints, handoff, compaction, and tool-format normalisation.
- Deadline planner with p50/p90 ETA, exhaustion forecasts, consent/cap gates, private routing,
  and savings reports.
- Studio web app with local auth, CSRF, SSE, and opt-in redacted analytics export.
- Managed `ops` CLI, desktop shell source, VS Code extension, and installable Studio PWA.
- Packaging scripts for Linux/Windows/macOS, a release workflow with SBOM and dependency audit,
  and a download manifest.
- Reproducible evaluation suite (30 tasks), resumable outcome matrix, replay simulator,
  dependency-free statistics, report generator, and performance harness.
- Security/chaos checks and `docs/LIMITATIONS.md`.

[Unreleased]: https://github.com/ops-local/ops/compare/v0.1.0.dev1...HEAD
[0.1.0.dev1]: https://github.com/ops-local/ops/releases/tag/v0.1.0.dev1
