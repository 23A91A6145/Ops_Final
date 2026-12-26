# FAQ

## What is Ops?

A local OpenAI-compatible gateway that routes coding-agent requests across free, local, and paid
providers using quota, deadlines, benchmarks, and test results. Tagline: *Never stall at a free
limit.*

## Is it free?

The software is open source. Providers set their own limits. Ops defaults to free/local only and
gates paid calls behind explicit consent and a spending cap.

## Does it create or rotate accounts to get more free quota?

No. That is abuse and is out of scope. Ops uses one account per provider, within the provider's
terms.

## Is it a benchmark winner?

No. The PART_11 evaluation is synthetic and recorded a no-win. See `docs/LIMITATIONS.md` and
`docs/reports/part11.md`. Treat performance as promising, not proven.

## Which providers work?

Nine are configured: mock, Ollama, OpenCode Zen, Groq, Gemini, OpenRouter, NVIDIA NIM, Hugging
Face, and Cerebras. See `docs/guides/provider-onboarding.md`. Status varies; verify with
`ops smoke`.

## Do I need API keys?

Only for hosted providers. Ollama and the mock provider need no key. Store hosted keys with
`ops keys set`, never in `ops.yaml`.

## Where are keys stored?

The environment first, then the OS keyring, then an encrypted fallback under `.ops/keys/`
(mode `0600`). Keys are never written to the repo, SQLite, logs, or prompts.

## Does it send my code to the cloud?

Only to providers you enable, and never for private paths if `privacy.local_only` is on. Private
routing fails closed when no local model is available. See `docs/guides/privacy.md`.

## What is the `private` virtual model?

A routing target that only selects providers/models allowed to see private content (local first,
no feedback-possible providers).

## What is the paid gate?

A consent + cap layer. Paid calls require `allow_paid: true`, a session consent, and a non-zero
cap. The default cap is `0`.

## How do I connect my coding agent?

Point it at `http://127.0.0.1:8787/v1` with model `auto`. See
`docs/guides/connect-agents.md` for OpenCode, Cline, Continue, and Aider.

## Which Python version?

`>=3.12,<3.15`. The project is developed and tested on 3.14.

## Does it work offline?

With Ollama or the mock provider, yes. Hosted providers require network access.

## What does "synthetic evaluation" mean?

The 30 tasks and 270 matrix rows were generated for the frozen harness, not collected from live
provider traffic on real repositories. The router comparison is valid within the harness but is
not a claim about real-world outcomes.

## How do I update provider limits?

Edit `limits.yaml` with `rpm`, `rpd`, `tpm`, `tpd`, `concurrency`, `reset_rule`,
`reset_timezone`, `source_url`, `verified_on`, and `confidence`. Use `UNKNOWN` when you cannot
source a number.

## Why does the docs build report a specific page count?

`python scripts/build_docs_site.py` renders every page listed in its `NAV` table into
`build/docs-site/` (currently 32). The count changes when pages are added to the nav.

## How do I report a security issue?

See `SECURITY.md`. Do not open a public issue for a vulnerability.

## How do I contribute?

See `CONTRIBUTING.md` and `CODE_OF_CONDUCT.md`.
