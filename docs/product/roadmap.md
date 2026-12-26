# Roadmap (P01)

Sequential, test-driven, ₹0. Each stage ends at a review gate; do not start the next stage until
the previous gate passes. Sizes: **S** ≈ 1–2 sessions, **M** ≈ 3–5, **L** ≈ 6+.

Progress: P01–P12 are implemented and locally verified (`P04_P05_GATE.md`, `P06_GATE.md`, `P07_GATE.md`, `P08_GATE.md`, `P09_GATE.md`, `P10_GATE.md`, `P11_GATE.md`, `P12_GATE.md`, `P13_GATE.md`). P06–P09 were accepted locally 2026-12-18; P11/P12 accepted locally 2026-12-19; P10 gate passed locally pending explicit review. P13 is **VERIFIED LOCALLY** with external blockers (credentials, GitHub Actions execution, OS sandbox/pentest, staging/deploy, native packaging). P14 release/desktop remains pending; see `PROJECT_STATUS.md` and `docs/architecture/current-state.md`. Latest prompt phase labels are mapped below; existing gate files remain authoritative.

## Phase-label map

| Latest prompt label | Existing roadmap label | Status |
|---|---|---|
| P06 audit/acceptance | audit gate | Accepted locally 2026-12-18 |
| P07 design system/shell | P04 | Gate passed |
| P08 auth/roles | P05 | Gate passed |
| P09 providers/model registry | P07 | Accepted locally 2026-12-18 (`P07_GATE.md`) |
| P10 router/quota | P08 | Accepted locally 2026-12-18 (`P08_GATE.md`); React `/quota` + `/router` and classic Studio surfaces implemented |
| P11 coding-agent | P09 | Accepted locally 2026-12-18 (`P09_GATE.md`) |
| P12 orchestration | P09/P10/P12 | Accepted locally 2026-12-19 (`P12_GATE.md`) | Workflow board, citations, approval gates, release-readiness planning check |
| P13 memory/index | P11 | Accepted locally 2026-12-19 (`P11_GATE.md`); memory APIs/UI, scoped index, poison tests |
| P13 QA/integration (latest prompt) | P13 | Verified locally 2026-12-19 (`P13_GATE.md`); external blockers explicit |
| P14 benchmark/eval | P08/P13 | Synthetic eval plus measured Router Lab comparisons |
| P15 deployment | P14 | Prepared/blocked; no release/tag/deploy |

| Stage | Goal | Key deliverables | Depends on | Size | Exit gate |
|---|---|---|---|---|---|
| **P03** | Clean monorepo scaffold | `apps/web` (React/Vite/TS/Tailwind), `packages/{contracts,shared,sdk}`, `infra/`, `scripts/`, env, CI | P02 | M | `dev.sh` starts both apps; `/next` loads; CI green |
| **P04** | Design system + parity shell | Tokens→Tailwind, components, app shell, palette, routes, Monaco | P03 | L | Route parity checklist; a11y/no-overflow checks |
| **P05** | Auth/roles/workspace isolation | Email verification, recovery, roles, account deletion, audit (backend + `/next` Onboarding UI) | P04 | L | Auth + isolation tests; no cross-tenant read (pytest `test_p05_auth_roles.py`) |
| **P06** | Database + API | Alembic, target entities, migrations, `/api/v1` read façade, pagination/filter/sort | P05 | L | ACCEPTED locally 2026-12-18: up/down round-trip, 16 P06 tests, 317 Python tests, 20 web tests, 46 a11y combos (`P06_GATE.md`) |
| **P07** | Provider gateway/model registry | Adapter contract tests, capability matrix, model availability rules, health, SSRF-safe calls | P06 | M | Each adapter passes contract tests; errors mapped; no fabricated live availability |
| **P08** | Router | Benchmarks, circuit breaker, retry-after, Router Lab comparison | P07 | M | Accepted locally 2026-12-18 (`P08_GATE.md`): explain records, paid/private invariants, bounded retries/circuits, measured Router Lab evidence |
| **P09** | Agent runtime | State machine, checkpoints, cancellation, approval records | P08 | L | Resume/cancel/timeout tests; trace complete |
| **P10** | Workspace tools | Monaco, terminal allow-list, Git status/diff/stage/commit, rollback | P09 | L | Gate passed locally 2026-12-19 (`P10_GATE.md`): path/secret/command safety tests, approval gates, rollback audit |
| **P11** | Memory/RAG | Memory page, indexing, opt-in deterministic embeddings, poisoning tests, retention | P10 | M | ACCEPTED locally 2026-12-19 (`P11_GATE.md`): isolation, deletion, ignore rules, poisoning tests; provider-backed embeddings still unverified |
| **P12** | SDLC workflows | Roadmap/task board, research citations, approval gates, release prep | P11 | L | ACCEPTED locally 2026-12-19 (`P12_GATE.md`): workflow APIs/store/UI/tests, restart persistence, planning-only readiness, no deploy/publish |
| **P13** | QA + security | E2E in CI, coverage gate, OWASP LLM mapping, a11y/perf reports | P12 | L | VERIFIED LOCALLY 2026-12-19 (`P13_GATE.md`): coverage 84.66%, Playwright/CDP smoke, Redis multi-instance, OWASP assessment; latest 2026-12-21 stabilization verification: 448 passed / 1 skipped, 84.18%, 59 web tests (12 files), Alembic head `0003_optimizer_evaluations`; prior local a11y 82 combos, all documented React routes implemented (server settings/export and Mission task board included), live auth journey 15/15, full isolated lifecycle 25/25, source package + `SHA256SUMS` verified; GitHub Actions NOT EXECUTED, live provider/pentest/sandbox blocked |
| **P14** | Release + desktop | Production build, Postgres deploy docs, installers, checksums, limitations | P13 | L | Pending: clean-install/backup-restore/full CI, Postgres runtime, native packaging, release approval |

## Cross-cutting workstreams (every stage)

- **Docs:** update product/architecture/guides; log progress under `docs/progress/`.
- **ADRs:** record any irreversible or cross-cutting decision.
- **Tests:** write/adjust tests before or with the change; never report unrun tests.
- **Security:** keep secrets out of code/logs; review new trust boundaries.
- **Budget:** no paid service; mock/Ollama first.

## Milestones

| Milestone | Stages | Evidence |
|---|---|---|
| M1 — Spec & architecture approved | P01–P02 | This directory + ADRs, reviewed |
| M2 — React shell at parity | P03–P04 | `/next` route parity, design checks |
| M3 — Multi-user safe backend | P05–P06 | Isolation + migration tests |
| M4 — Trustworthy agent loop | P07–P10 | Contract/router/agent/tool safety tests |
| M5 — Memory + SDLC | P11–P12 | Isolation, citations, approval E2E |
| M6 — Release candidate | P13–P14 | All gates, limitations, artifacts |

## Stop conditions

Stop and ask the user when:
- A decision changes the stack, data model, or trust boundary irreversibly.
- A required library or service is not free/open-source.
- A test cannot be run in the environment (state it; do not claim it passed).
- Scope grows beyond the current stage.
