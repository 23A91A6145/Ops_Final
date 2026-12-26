# Day 12 inputs — launch, docs site, paper, business package

Defaults are inferred from the Day 11 artifacts. Rows marked `UNKNOWN` were not supplied and
must not be invented. Every public claim must link to a table, fixture, or report in this repo.

## Headline numbers (from Day 11, synthetic)

Use these exactly, always labelled synthetic:

| # | Number | Source |
|---|---|---|
| 1 | 30-task frozen suite; 270-row synthetic outcome matrix; 44 replay summaries | `docs/reports/part11.md`, `eval/outcomes/matrix.jsonl`, `eval/replay/replay.json` |
| 2 | Ops 0.700 vs best-single 0.900 at 25 requests/day (relative -22.2%, CI [-0.433, -0.100], Holm p 0.125); both 1.000 at 50/100/200 | `docs/reports/part11.md` |
| 3 | Routing p95 37.944 ms, startup 51.166 ms, peak RSS 107.41 MiB on this host | `docs/reports/part11_performance.json` |

Do **not** describe number 2 as a win. It is an honest synthetic no-win result for the
pre-registered target.

## Launch channels (planned, not sent)

| Channel | Status |
|---|---|
| GitHub repository + release | prepared locally; tag/publish pending explicit approval |
| Show HN (Hacker News) | draft only; posting pending approval |
| Reddit r/LocalLLaMA | draft only; posting pending approval |
| dev.to / blog | draft outline |
| LinkedIn | draft outline |
| College groups / incubation cell | outreach list only |

## Trial users

| Item | Value |
|---|---|
| Target | 5 people install and run one task |
| People confirmed | UNKNOWN — no trial users were available in this offline session |
| Install time, first-task success, quotes | UNKNOWN — not measured |
| Top 3 confusing steps | UNKNOWN — requires real trials |

The docs are still written and tested against the local mock gateway so a new user can follow
them without live provider keys.

## Team and contact

| Item | Value |
|---|---|
| Team ownership split | UNKNOWN — no written split supplied |
| Project mailbox | UNKNOWN — use the repository issue tracker until a mailbox exists |
| Maintainer names | Ops contributors (placeholder; fill before publication) |

## Publishing prerequisites (external, need approval)

- arXiv author registration and endorsement: `UNKNOWN`.
- Zenodo account and DOI minting: `UNKNOWN`.
- GitHub Pages enablement: repository settings action, requires owner approval.
- Demo video recording/upload: not recorded; script is in `business/demo_script.md`.
- Any paid provider budget: none; default is no spend.

## Privacy and claims rules

- Never claim real users, stars, downloads, revenue, or a benchmark win — none exist yet.
- Label every evaluation number `synthetic`.
- Do not publish anyone's personal contact details without consent.
