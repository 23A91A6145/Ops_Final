# Personas and user journeys (P01)

## 1. Personas

### P1 — Aarav, solo indie developer
- **Context:** Ships side projects; uses free tiers and one cheap paid key occasionally.
- **Goals:** Finish tasks quickly; avoid surprise spend; know when free quota resets.
- **Pains:** Rate-limit stalls; opaque model choice; tools that silently switch to paid.
- **Needs:** Deadline planning, quota forecast, paid consent, clear evidence.

### P2 — Meera, CS student
- **Context:** Runs Ollama on a laptop; learning agent architecture.
- **Goals:** Understand routing and diffs; use only local models.
- **Pains:** Heavy setup; hidden prompts; magic behaviour she cannot inspect.
- **Needs:** Local-first mode, explain records, readable plan/decision UI.

### P3 — Rohan, open-source contributor
- **Context:** Many repositories; reviews changes before committing.
- **Goals:** Safe multi-file edits, diffs, tests, review gates.
- **Pains:** Agents that overwrite files or run commands without consent.
- **Needs:** Path safety, diff review, approval gates, verifier.

### P4 — Sana, freelance developer
- **Context:** Client code under NDA; privacy-sensitive.
- **Goals:** Keep private code local; prove no external leakage.
- **Pains:** Providers training on prompts; unclear data flow.
- **Needs:** Private-path gate, feedback-model blocking, redacted exports.

### P5 — Small self-hosted team (2–5)
- **Context:** Shared gateway on a trusted LAN.
- **Goals:** Shared providers, audit trail, role separation.
- **Pains:** Current build is single-operator; no org/workspace isolation.
- **Needs:** Organizations/workspaces, roles, audit (future, P05/P06).

## 2. Core journeys (all 20)

Status reflects the current tree. "Gap" is the next work item.

| # | Journey | Ideal steps | Current support | Gap |
|---|---|---|---|---|
| 1 | First-time registration | Open app → create admin (email + ≥10-char password) → land in onboarding | **Implemented** (`authView`, `/auth/signup`) | Email verification absent |
| 2 | Secure login | Enter credentials → session cookie + CSRF → home | **Implemented** (`/auth/login`, `auth/service.py`) | Recovery/OAuth/MFA absent |
| 3 | Initial workspace setup | Pick mode, provider, privacy ack, agent → finish | **Implemented** (onboarding steps + workspace-scoped project entities/API) | — |
| 4 | Create a project | Name → root path → profile detection | **Implemented locally** (Projects page/API, root containment, profile detection) | — |
| 5 | Import a Git repository | Paste URL → clone → select branch | **Implemented locally** (Projects import form/API, https/file URL rules) | Live remote credentials/network smoke unverified |
| 6 | Connect a model provider | Choose provider → paste key → save | **Implemented** (Studio Models, secret store) | Some providers unverified |
| 7 | Test model availability | Click Check / send probe → status | **Implemented (config-only check)**; real `ops smoke` | In-UI live probe limited |
| 8 | Select a preferred model | Manual pin or `auto` | **Implemented** (router modes/pins) | Per-task UI polish |
| 9 | Start a coding session | Enter task + root + deadline + verify → run | **Implemented** (`sessionForm`, `/agents/run`) | No interactive terminal |
| 10 | Plan a development task | Input task/deadline → generate plan | **Implemented** (Planner, `/v1/ops/plan`) | Plan edit/reorder absent |
| 11 | Review the plan | See steps, tokens, ETA, confidence, paid flag | **Implemented** (Session/Planner plan tab) | Approval per step absent |
| 12 | Execute code changes | Agent proposes/apply file ops with diffs | **Implemented** (`agents/workspace.py`, `coding.py`) | Explicit approve/reject dialog |
| 13 | Review diffs | Inspect before/after and touched files | **Implemented** (session inspector, workspace diffs) | Monaco diff viewer absent |
| 14 | Run tests | Enable verify → allow-listed command runs | **Implemented** (`verifier/runner.py`) | Test discovery UI partial |
| 15 | Approve changes | Gate risky changes before applying | **Partial** (reviewer/risk) | No explicit approval record/UI |
| 16 | Commit changes | Stage/commit with message | **Missing** | Git integration |
| 17 | Export/download project | Package workspace or redacted data | **Partial** (analytics export preview) | Project archive export |
| 18 | Manage project history | List sessions/decisions/checkpoints | **Implemented** (Mission, session history, decisions) | Project-scoped history |
| 19 | Continue previous sessions | Resume from checkpoint/events | **Implemented** (`/checkpoints`, `/resume`, session UI) | Cross-restart UX |
| 20 | Deploy and maintain | Plan checks → approved deploy | **Partial** (deployment docs/scripts) | No deploy integration (excluded) |

## 3. Journey notes and edge cases

- **Registration:** second signup is blocked once a user exists; the UI switches to sign-in.
- **Provider check:** Studio "Check" validates configuration only; a real network probe is a
  separate `ops smoke --provider <name>` step. Do not describe Check as a live call.
- **Private content:** private patterns force routing away from feedback/paid providers. Deny is
  the safe default.
- **Deadline:** if the estimate exceeds the deadline, the plan is marked at risk; execution still
  requires user action.
- **Verification:** if no test command is configured, verification is reported as **skipped**, not
  passed.
- **Paid spend:** zero cap means no paid spend unless a consent flow raises it.
- **Untrusted content:** uploaded files, repository content, and web results are data, never
  instructions.
