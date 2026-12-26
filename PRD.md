# PRD — Ops (Adaptive Model Optimizer)

## 1. Product statement

Ops is a local control layer for AI coding agents. It keeps a task moving when a model hits a free limit by choosing another model the user already has access to, preserving context, and verifying the result with tests, lint, or build.

Tagline: **Never stall at a free limit. Ops finishes your task by your deadline, inside your limits.**

## 2. Problem

Free and cheap coding-agent tiers stop mid-task. The user then waits for a reset, manually changes providers, or loses context by switching by hand. Existing tools route on price or quality, but do not plan against the user's deadline plus every provider's remaining quota, reset time, expiry, and privacy rules.

### Pain points

1. A free tier returns `429` or quota exhausted errors mid-task.
2. Manual switching breaks tool-call formats and loses context.
3. Users do not know which remaining quota to spend first.
4. Students and indie developers cannot predict whether a task will finish before a deadline.
5. Privacy-minded users cannot easily force local-only routing.
6. Researchers lack a reproducible testbed for quota- and deadline-aware routing.

## 3. Target users and personas

| Persona | Pain | Current tool | Job to be done |
|---|---|---|---|
| Student developer | Free credits reset before assignment deadline | OpenCode free tier, ChatGPT trial | Finish a coding task without paying or waiting |
| Indie developer | Owns several API keys but wastes quota on wrong models | Manual provider switching | Spend each provider's quota efficiently |
| Privacy-minded developer | Private code must not reach training-risk endpoints | Ollama only | Route private projects locally without manual config |
| Researcher | Router papers ignore quota expiry and execution feedback | Custom scripts | Reproduce routing experiments under realistic limits |
| Small team lead | Members hit shared limits at different times | Spreadsheet/key sharing | Coordinate bring-your-own-key usage with clear reports |

## 4. Product family

| Product | Scope | Audience |
|---|---|---|
| Ops Core | Open-source local gateway, quota tracker, router, verifier, handoff, planner | Developers, students, researchers |
| Ops Studio | Web dashboard and desktop shell for Core | All Core users |
| Ops for Editors | VS Code extension showing status, decisions, plan | Editor users |
| Ops Mobile | PWA/remote client for approve, monitor, submit | On-the-go users |
| Ops Data Hub | Provenance-tracked model, limit, price, benchmark data | Ops, paper, future API |
| Ops Pro | Later: sync, team quotas, analytics, hosted reports | Teams |

## 5. User journey

1. Install Ops locally with `ops init`.
2. Connect existing coding agent to `http://127.0.0.1:8787/v1`.
3. Add only keys the user owns; free-only mode is the default.
4. Submit a task with an optional deadline.
5. Ops classifies the step and checks hard constraints: privacy, quota, tools, context, cost consent.
6. Ops selects a model and records a plain-language explanation.
7. On limit hit or failure, Ops checkpoints work, normalises tool format, and retries with another model.
8. Verifier runs the project's test/lint/build commands.
9. Dashboard shows current model, quota left, next reset, ETA, switch log, and why.
10. Task finishes inside limits, or Ops clearly reports options: wait, approve paid step, reduce scope.

## 6. Functional scope

### Must have for v0.1

- OpenAI-compatible `/v1/chat/completions` with streaming and tools.
- Virtual models: `auto`, `private`, `cheap`, `fast`.
- Provider adapters: mock, Ollama, OpenRouter, Groq, Gemini, OpenCode Zen where permitted.
- Quota tracker with RPM/RPD/TPM/TPD, reset rules, expiry, headers, and `429` handling.
- Router with hard constraints, scoring, preferences, and explanations.
- Verifier using project-defined commands.
- Checkpoint and handoff with tool-format normalisation.
- Deadline planner with ETA, confidence, risks, and re-planning.
- Free-only default and explicit paid consent gate.
- Local-only private mode.
- Data Hub with provenance for model, limit, price, benchmark, news, and review data.
- CLI, web dashboard, docs, evaluation suite, and reproducible reports.

### Should have

- Thompson sampling per task type and model.
- Exhaustion forecast and savings report.
- Desktop shell and VS Code extension.
- Android PWA remote client.
- Weekly self-benchmark.

### Non-goals for v1

- Not a new IDE or a new agent loop from scratch.
- Not a model trainer.
- Not a multimodal studio.
- Not account rotation, credential pooling, or limit evasion.
- Not a promise of frontier accuracy; the promise is completion under limits.
- Not hosted billing for other people's API spend.

## 7. Success metrics

| ID | Metric | Target |
|---|---|---|
| SC-1 | Demo task finishes after forced limit with zero lost work | Pass |
| SC-2 | Tasks completed per fixed quota vs baselines | Report real number; target +20% relative |
| SC-3 | Routing overhead p95 excluding model latency | <150 ms |
| SC-4 | Linux install-to-first-task | <10 minutes |
| SC-5 | Outside users completing a free-tier task | >=5 |
| SC-6 | Reproduction command rebuilds tables | Pass |

## 8. Business model

Open-core is the default: free Core, later paid Pro for sync, team quotas, analytics, and hosted reports. Bring-your-own-key remains mandatory. Sponsorships, grants, setup services, and small dev-tool asset sales may be explored after traction. Revenue in the first 2–3 months is likely small or zero.

## 9. Risks

| Risk | Impact | Mitigation |
|---|---|---|
| Free-tier limits change | Medium | YAML limits with `verified_on`, mocks, official sources |
| Tool-call formats break | High | Contract fixtures, normaliser, text-JSON fallback |
| Small models fail tasks | Medium | Cascade, verifier, strongest-free escalation |
| Provider terms change | High | Own keys only, no rotation, official APIs only |
| Privacy incident | High | Keyring, redaction tests, local-only mode |
| Claims exceed evidence | High | Pre-registered evaluation, honest limitations |

## 10. Requirement traceability

| Pain | Requirement area | Why it matters |
|---|---|---|
| Limit stops task | FR-09, FR-04, FR-10 | Switch, quota awareness, no lost work |
| Manual switching breaks context | FR-10, FR-11 | Checkpoint and tool normalisation |
| Unknown remaining quota | FR-04, FR-05, FR-27 | Tracker and forecast |
| Deadline uncertainty | FR-14, NFR-10 | Plan, ETA, explanation |
| Privacy concern | FR-16, FR-15 | Local-only and cost gate |
| Research reproducibility | FR-25, FR-26 | Mock/replay/evaluation |

## 11. Definition of done for Day 1

Day 1 is complete when this repo has the PRD, SPEC, AGENTS, DECISIONS, research notes, Data Hub design, business notes, green CI, and a verified OpenCode free-model rotation log. It is not a claim of production scale.
