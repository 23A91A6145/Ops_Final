# Day 12 conclusion — launch and business package

Day 12 assembled the launch materials: a static docs and download site with a GitHub Pages
workflow, release metadata, a preprint draft, a pitch deck and one-pager, a data room, an
outreach list, and a 30/60/90 plan. The deliverables are prepared locally and honestly. External
actions that need accounts, real people, or owner approval — tagging a release, recording the
demo, posting publicly, minting a DOI, submitting to arXiv — were **not** performed.

## What was produced

- **Docs + download site.** `scripts/build_docs_site.py` (standard library only) builds 32 pages
  from existing Markdown plus a download page from `web/site/downloads.json`.
  `.github/workflows/docs.yml` deploys it to GitHub Pages.
- **New guide pages.** Home, quickstart, free-vs-paid, routing, deadline planner, privacy,
  troubleshooting, API reference, and a research index, all linked from the site nav.
- **Completion pass.** Added the master action plan (`docs/ACTION_PLAN.md`), provider onboarding,
  operator runbook, release checklist, support, FAQ, and glossary pages, plus
  `scripts/preflight.py` and its tests. The builder now copies linked SVG figures and rewrites
  underscore links; the built site has 0 broken internal links.
- **Release metadata.** `CHANGELOG.md`, `SECURITY.md`, `CONTRIBUTING.md`, `CODE_OF_CONDUCT.md`,
  `CITATION.cff`, `.zenodo.json`, and `THIRD_PARTY_NOTICES.md`.
- **Preprint.** `paper/ops.md` follows the plan's outline with `[CITE]` markers and a
  submission checklist in `paper/README.md`.
- **Business package.** `business/pitch_deck.md` (10 slides), `business/one_pager.md`,
  `business/demo_script.md`, `business/dataroom/` (index, architecture, evaluation, metrics,
  team template, legal, dependencies), `business/outreach_list.md` (20 targets, none contacted),
  and `business/plan_30_60_90.md`.
- **Inputs.** `inputs/day12_inputs.md` records the headline numbers and marks missing external
  inputs `UNKNOWN`.

## Acceptance status

| PART_12 requirement | Result |
|---|---|
| v0.1.0 tagged; downloads verified from a clean machine | **Not done** — release prepared, tag/publish needs owner approval; no clean-machine run |
| Docs site live; 5 trial users completed install | **Partial** — site builds and deploys by workflow locally; not deployed; trial users `UNKNOWN` (none) |
| Demo video published; preprint submitted or ready | **Partial** — script ready, no video; preprint draft ready, not submitted (citations unverified) |
| Deck, one-pager, data room, outreach list complete | **Done** (materials); outreach not sent |
| Limitations and security pages published | **Done** in the local site (`docs/LIMITATIONS.md`, `SECURITY.md`) |

## Evidence

- Docs site: `python scripts/build_docs_site.py` wrote **32 pages** to `build/docs-site` with 0
  broken internal links.
- Tests: the docs-site builder has unit tests (`tests/unit/test_docs_site.py`) and the preflight
  has `tests/unit/test_preflight.py`.
- The evaluation evidence is unchanged from Day 11: **synthetic, no win**. Ops 0.700 vs
  best-single 0.900 at 25 requests/day; both 1.000 at 50/100/200. Not a benchmark claim.
- Full test/lint/type results are recorded in `PLAN.md` and the daily log for the final run.

## Honest limitations

- No real trial users, install times, quotes, demo video, live evaluation, DOI, or arXiv
  submission.
- No tagged release or commit; the user did not request either.
- Team names, ownership split, and project mailbox are `UNKNOWN`.
- The docs site is built and tested locally; GitHub Pages enablement is a repository setting the
  owner must turn on.
- `[CITE]` markers in the paper must be replaced with verified references before submission.
- `.zenodo.json` takes precedence over `CITATION.cff` on Zenodo; keep both consistent.

## Next

Do the human/external steps in order: fill the team and trial inputs, enable Pages, record the
demo, tag v0.1.0 from a clean machine, verify citations and mint a DOI, then run the live study.
Until then, the public story is: runnable, reproducible, and honest — not proven better.
