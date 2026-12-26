# Ops — Adaptive Model Optimizer

Ops is a local, OpenAI-compatible control layer for AI coding agents. It routes each request
across the models you already have access to, using quota, deadline, privacy, tool support, and
verification results. **Never stall at a free limit.**

## What it does

- Sits between your agent (OpenCode, Cline, Continue, Aider) and your model providers.
- Tracks RPM/RPD/TPM/TPD quota with sourced limits and reset windows.
- Plans work against both your **deadline** and your **remaining quota**.
- Switches models on a forced limit, checkpoints, and resumes.
- Uses your tests/lint/build as ground truth, not a benchmark guess.
- Is free-first: paid spend needs explicit consent, and there is no account rotation.

## Install in three commands

```bash
python3 -m venv .venv && . .venv/bin/activate
python -m pip install -e ".[dev]"
ops start --mock
```

Open `http://127.0.0.1:8787/app/` for Studio, or point your agent at
`http://127.0.0.1:8787/v1` with model `auto`.

## Honest status

Ops is **beta-quality and launch-ready**, not production-at-scale. The evaluation pipeline is
reproducible, but its current numbers are **synthetic** and show **no win** over best-single
(Ops 0.700 vs 0.900 at 25 requests/day; both 1.000 at 50/100/200). Do not cite those numbers as
a benchmark result. See [Limitations](limitations.html) before deciding anything important.

## Where to go next

- [Download](download.html) and [Quickstart](quickstart.html)
- [Connect your agent](connect-agents.html)
- [Provider onboarding](provider-onboarding.html) — add a key and run a smoke test
- [Routing](routing.html), [Deadline planner](deadline.html), [Privacy](privacy.html)
- [Operator runbook](operator-runbook.html) — day-to-day commands and incidents
- [API reference](api.html)
- [Release checklist](release-checklist.html), [Support](support.html), [FAQ](faq.html),
  [Glossary](glossary.html)
- [Security](security.html), [Contributing](contributing.html)

The full post-launch sequence lives in `docs/ACTION_PLAN.md` in the repository.
