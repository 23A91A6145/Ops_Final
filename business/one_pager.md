# Ops — one-pager

**Never stall at a free limit.**

## Problem

Free and cheap coding-agent tiers stop mid-task. Users wait, reconfigure by hand, and lose
context. Work is rarely planned against both the deadline and every provider's remaining quota.

## Product

Ops is a local, OpenAI-compatible control layer for AI coding agents. It routes each step across
the models you already have access to, using quota, deadline, privacy, tool support, and test
results.

- Works with OpenCode, Cline, Continue, and Aider (base URL `http://127.0.0.1:8787/v1`).
- Virtual models `auto`, `private`, `cheap`, `fast`.
- Checkpoint and handoff on a forced switch; explain record for every decision.
- Free-first; paid spend needs explicit consent; private mode fails closed.
- Local-first storage, keyring secrets, loopback by default.

## Proof (honest)

- Working beta: gateway, Studio web app, CLI, desktop source, VS Code extension, installable PWA.
- Reproducible harness: frozen 30-task suite, 270-row synthetic outcome matrix, 11 replay policies.
- Performance (mock gateway, one host): routing p95 37.944 ms, startup 51.166 ms, peak RSS
  107.41 MiB.
- **No live benchmark win, users, stars, or revenue yet.** The synthetic evaluation is a no-win
  (Ops 0.700 vs best-single 0.900 at 25 requests/day; ties at 50/100/200). See
  `docs/LIMITATIONS.md`.

## Ask

- 5 pilot users to install and complete one task, with install time and feedback.
- Feedback or partnership conversations with developer-tool builders.
- Mentorship, an open-source grant, or incubation support.
- Not seeking a priced round; no valuation is claimed.

## Links

- Source: https://github.com/ops-local/ops
- Docs and downloads: generated from this repository (`scripts/build_docs_site.py`).
- License: MIT. Ops works with OpenCode and other agents; it is not built by the OpenCode team.
