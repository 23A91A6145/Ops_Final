# User stories and acceptance criteria (P01)

Format: `US-<epic>-<n>`. Each story is testable. Existing behaviour cites code; future stories
name the stage that will deliver them.

## AUTH — Identity

| ID | Story | Acceptance criteria | Status |
|---|---|---|---|
| US-AUTH-01 | As a first user, I create the local admin account. | Signup rejects passwords under 10 chars; second signup is blocked; user lands in onboarding. | Implemented |
| US-AUTH-02 | As a returning user, I sign in and keep a session. | Wrong password returns a generic error; successful login sets cookie + CSRF; session is throttled after repeated failures. | Implemented |
| US-AUTH-03 | As a user, I sign out everywhere in the app. | Event stream stops; session data is cleared; UI returns to auth; no post-logout API errors. | Implemented |
| US-AUTH-04 | As a user, I recover a forgotten password. | Reset flow issues a single-use token and expires it. | Missing (P05) |
| US-AUTH-05 | As a user, I verify my email. | Verification token is required before sensitive actions. | Missing (P05) |
| US-AUTH-06 | As a team owner, I assign roles. | Owner/admin/developer/viewer enforced server-side. | Missing (P05) |

## PROV — Providers

| ID | Story | Acceptance criteria | Status |
|---|---|---|---|
| US-PROV-01 | As an operator, I connect a provider. | Key is stored in secret store; API returns only `key_present`. | Implemented |
| US-PROV-02 | As an operator, I test a provider. | "Check" reports config status; a separate smoke test performs a real call. | Implemented (config-only check) |
| US-PROV-03 | As an operator, I discover models. | `/v1/models` lists configured providers/models; unknown stays unknown. | Implemented |
| US-PROV-04 | As an operator, I disable a provider. | Disabled providers are not routed to; change audited. | Implemented |
| US-PROV-05 | As an operator, I never leak keys. | Keys never appear in logs, responses, exports, or the browser. | Implemented |
| US-PROV-06 | As an operator, I see capability gaps. | Unsupported tool/stream/embedding calls fail clearly. | Partial (P07) |

## ROUTE — Routing and quota

| ID | Story | Acceptance criteria | Status |
|---|---|---|---|
| US-ROUTE-01 | As a user, I let Ops pick a model automatically. | Route respects capability, quota, privacy, consent, deadline. | Implemented |
| US-ROUTE-02 | As a user, I pin a model. | Pinned compatible model is used; incompatible pin is rejected. | Implemented |
| US-ROUTE-03 | As a user, I see why a model was chosen. | Explain record persisted and exposed. | Implemented |
| US-ROUTE-04 | As a user, I avoid paid spend. | Zero cap blocks paid; consent required otherwise. | Implemented |
| US-ROUTE-05 | As a user, I protect private code. | Private-pattern tasks never route to feedback/paid providers. | Implemented |
| US-ROUTE-06 | As a user, I see quota exhaustion ahead. | Forecast shows ETA/probability with estimate labels. | Implemented |
| US-ROUTE-07 | As a user, I compare models side by side. | Router Lab runs comparable probes and shows results. | Implemented (P08) |

## AGENT — Runtime

| ID | Story | Acceptance criteria | Status |
|---|---|---|---|
| US-AGENT-01 | As a user, I start a coding session. | Task, root, deadline, verify are validated; run id returned. | Implemented |
| US-AGENT-02 | As a user, I watch progress live. | Typed events stream; UI updates without full repaint. | Implemented |
| US-AGENT-03 | As a user, I cancel a run. | Cancel stops further tool calls and reports state. | Implemented |
| US-AGENT-04 | As a user, I resume after a stall. | Checkpoint restores context; resume is bounded. | Implemented |
| US-AGENT-05 | As a user, I review the agent's plan. | Steps show title, type, tokens, seconds, risk. | Implemented |
| US-AGENT-06 | As a user, I approve risky changes. | High-risk diffs require explicit approval. | Implemented (P09) |
| US-AGENT-07 | As a user, I keep an execution trace. | Agent events, decisions, and diffs are retained. | Implemented (P09) |

## WORK — Workspace

| ID | Story | Acceptance criteria | Status |
|---|---|---|---|
| US-WORK-01 | As a user, I browse project files. | Tree is rooted; ignores respected; traversal blocked. | Implemented |
| US-WORK-02 | As a user, I open and edit a file. | Content loads; save is atomic and size-capped. | Implemented |
| US-WORK-03 | As a user, I see a diff. | Unified diff is shown for each change. | Implemented |
| US-WORK-04 | As a user, I use a real editor. | Monaco tabs, search, diagnostics. | Implemented (P10) |
| US-WORK-05 | As a user, I run a command safely. | Allow-list, timeout, output cap, audit. | Implemented (P10; not a sandbox) |
| US-WORK-06 | As a user, I use Git. | Status/diff/stage/commit; destructive ops gated. | Implemented (P10) |
| US-WORK-07 | As a user, I import a repository. | Clone URL, branch select, path validation. | Implemented (P10) |
| US-WORK-08 | As a user, I roll back a change. | Original content restorable with audit. | Implemented (P10) |

## MEM — Memory

| ID | Story | Acceptance criteria | Status |
|---|---|---|---|
| US-MEM-01 | As a user, I keep project memory. | PLAN/MEMORY/DECISIONS/QUOTA files are atomic and redacted. | Implemented |
| US-MEM-02 | As a user, I control context size. | Token budget + compaction with visible summary. | Implemented |
| US-MEM-03 | As a user, I search my codebase. | Indexed search/symbols with ignore rules. | Implemented |
| US-MEM-04 | As a user, I inspect/delete memory. | Memory page with per-project controls. | Implemented (P11) |
| US-MEM-05 | As a user, I resist memory poisoning. | Untrusted text cannot silently become policy. | Implemented (P11; tested policy rejection, labels, redaction, delimiter escaping) |

## UI — Product surfaces

| ID | Story | Acceptance criteria | Status |
|---|---|---|---|
| US-UI-01 | As a user, I navigate every screen. | All routes render; no broken navigation; deep links work. | Implemented |
| US-UI-02 | As a user, I use dark high-contrast by default. | Obsidian is default; themes persist; effects toggle. | Implemented |
| US-UI-03 | As a user, I use only the keyboard. | Palette, shortcuts, focus states, no traps. | Partial (P13) |
| US-UI-04 | As a user, I see empty/loading/error states. | Every view handles empty and failure cases. | Implemented |
| US-UI-05 | As a user, I use a React app. | React shell reaches route parity before cutover. | Implemented locally for documented routes (classic account/settings depth still incremental) |
| US-UI-06 | As a user, I view projects/usage/memory/account pages. | Dedicated pages wired to real APIs. | Implemented locally (Projects, Memory, Quota; account depth links to classic Studio) |

## QA — Quality and release

| ID | Story | Acceptance criteria | Status |
|---|---|---|---|
| US-QA-01 | As a maintainer, I run the full suite. | pytest/ruff/mypy/Studio/VS Code/docs pass. | Implemented |
| US-QA-02 | As a maintainer, I catch regressions in the browser. | E2E runs in CI with console/network assertions. | Implemented locally (CI configured, GitHub Actions not executed) |
| US-QA-03 | As a security reviewer, I see threat coverage. | OWASP LLM mapping with tests per risk. | Partial (P13) |
| US-QA-04 | As a maintainer, I ship a release candidate. | Clean install, migrations, backup, smoke, limitations. | Partial (P14) |
