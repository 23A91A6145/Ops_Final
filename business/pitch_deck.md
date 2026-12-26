# Ops — pitch deck (10 slides)

Draft for feedback and pilot conversations. Every number links to a table or report in this
repository. Do not present the synthetic evaluation as a win, and do not claim users, revenue,
or a valuation that do not exist.

---

## Slide 1 — Problem

Coding agents stop mid-task when a free tier runs out. Users wait hours or days, or reconfigure
by hand, and lose context. Nobody plans work against **both** the deadline and every provider's
remaining quota.

## Slide 2 — Why now

- Free and cheap coding models are abundant but heterogeneous and finite.
- Agents (OpenCode, Cline, Continue, Aider) already speak one OpenAI-compatible protocol.
- Teams and students want to finish work without paying per token, and to keep code private.

## Slide 3 — Product

**Ops** is a local control layer between your agent and your models.

- OpenAI-compatible gateway with `auto`, `private`, `cheap`, `fast`.
- Quota-aware, deadline-aware routing with an explain record for every switch.
- Checkpoint and handoff so a forced switch resumes, not restarts.
- Tests/lint/build as ground truth; free-first with an explicit paid consent gate.

## Slide 4 — Demo

Forced-limit flow (2–3 minutes, see `business/demo_script.md`):

1. Agent stops at a provider limit.
2. Ops switches to another allowed model.
3. Resumes from a checkpoint.
4. Verification passes; the decision is explained.

## Slide 5 — How it works

- Quota tracker with sourced limits and reset windows.
- Router: hard constraints → weighted score → guarded bandit.
- Sandboxed verifier; no shell, allow-listed checks only.
- Deadline planner with p50/p90 ETA, risks, and options.
- Local storage, keyring secrets, loopback by default.

## Slide 6 — Differentiation

| Common approach | Ops |
|---|---|
| One model per tool | Routes per step across a curated pool |
| Price-only routing | Deadline **and** quota, plus privacy and tools |
| Retry on 429 | Checkpoint + handoff + verifier-driven escalation |
| Benchmark guess | Your tests are the signal |
| Cloud control plane | Local-first, bring-your-own-key |

## Slide 7 — Traction / metrics so far (honest)

- Working product: gateway, Studio, CLI, desktop source, VS Code extension, PWA.
- Reproducible harness: 30-task frozen suite, 270 synthetic matrix rows, 11 policies.
- CI checks: 254 tests (a later count may differ) and a performance baseline on one host.
- **No external users, stars, revenue, or live benchmark win yet.** The synthetic result is a
  no-win; the next milestone is a live study and real trial users.

## Slide 8 — Evaluation

- Preregistered protocol; frozen suite hash; paired statistics with CIs and Holm correction.
- Honest current result (synthetic): Ops 0.700 vs best-single 0.900 at 25 requests/day; all
  policies saturate at 50/100/200 requests/day. Not a benchmark claim.
- Next: curated 5–8 model pool, dated limits, 10–20 live tasks, wall-clock including waits.

## Slide 9 — Business model and roadmap

- **Open-core:** free Core (MIT). Paid **Pro** later: encrypted sync, team quota coordination,
  hosted reports, support — bring-your-own-key stays mandatory.
- Never resell or pool provider quota; no limit evasion.
- 30/60/90: get to 100 installs and fix issues → Pro prototype and partnerships → choose
  community growth, grant/incubation, or acquisition conversations backed by traction.
- Reality: revenue in the first 2–3 months is likely small or zero.

## Slide 10 — Team and ask

- Team: Ops contributors — **fill in names, roles, and a written ownership split before sharing.**
- What we have: a working launch-ready beta and reproducible evaluation.
- Ask: 5 pilot users, feedback from developer-tool builders, and mentorship or a small
  open-source grant/incubation. **Not** a priced round and not a claimed valuation.

Contact: repository issue tracker until a project mailbox exists. Do not publish personal contact
details without consent.
