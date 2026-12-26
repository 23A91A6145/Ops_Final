# PART 12 — Day 12: Launch, Docs Site, Paper, Business Package

## 0. Snapshot
- **Goal:** ship v0.1, publish docs and downloads, post the preprint, record the demo, and assemble the founder/investor/buyer package.
- **You will have:** tagged release, docs + download site (GitHub Pages), demo video, preprint on arXiv (or ready to submit), Zenodo DOI, pitch deck + one-pager, data room, outreach list, 30/60/90-day plan.
- **Experience:** a launch is mostly communication. Be factual and modest; show the forced-limit demo, the results table, and the install in 3 commands.
- **Business track:** this is the entrepreneurship deliverable day. Prepare for questions: "why you", "why now", "what's defensible", "who pays".

## 1. Your inputs (`inputs/day12_inputs.md`)
| Input | Where | How | When |
|---|---|---|---|
| Headline numbers (3) | Day 11 results | exact values with CIs | 08:30 |
| Launch channels | you | GitHub, Hacker News (Show HN), Reddit (r/LocalLLaMA), dev.to, LinkedIn, college groups | 08:30 |
| 5 trial users | friends/classmates | send install link, ask them to time install → first task | 09:00 |
| Team ownership note | team | agreed split in writing | 09:00 |
| Contact/email for the project | you | a project mailbox | 09:00 |

## 2. Tasks

### T-12.1 Docs and download site
Generate from Markdown (MkDocs/Docusaurus/Astro, free GitHub Pages). Pages: Home, Download (from downloads.json), Quickstart, Connect your agent (OpenCode, Cline, Continue, Aider), Providers (limits with dates), Free vs Paid, Routing and "why this model", Deadline planner, Privacy and private mode, Data Hub (sources and provenance), API reference, Troubleshooting, Limitations, Security, Contributing, Research.
Prompt (P-07): "Write docs/guides/<page>.md; verify each command exists; include expected output and troubleshooting."
Accept: a new user succeeds from the docs alone.

### T-12.2 Trial run with real users
Five people install and run one task. Record: install time, first-task success, confusing steps, quotes. Fix the top 3 issues today.

### T-12.3 Demo video (2–3 min)
Script: (1) problem: agent stops at limit (10 s) (2) Ops: add task + deadline, plan with ETA (30 s) (3) forced limit → automatic switch → resume → tests pass (60 s) (4) results table and savings (30 s) (5) install in 3 commands (20 s). Add captions.

### T-12.4 Release v0.1.0
Update CHANGELOG, README (badges, quickstart, GIF), LICENSE, THIRD_PARTY_NOTICES, SECURITY.md, CONTRIBUTING.md, CODE_OF_CONDUCT.md, CITATION.cff. Tag, run release workflow, verify checksums, publish GitHub Release.

### T-12.5 Preprint
```
Using the outline in OPS_PROMPT_PLAN section 11 and ONLY the numbers in eval/results/,
write paper/ops.tex or ops.md: abstract, intro, related work with [CITE] markers, problem
formulation, system, setup, results, ablations, calibration, limitations, ethics, conclusion.
Do not invent citations or numbers.
```
Then verify every citation manually; mint a Zenodo DOI for code+data; submit to arXiv (endorsement may be required) `[verify]`.

### T-12.6 Pitch deck and one-pager
10 slides: problem · why now · product · demo · how it works · differentiation · traction/metrics so far · evaluation · business model & roadmap · team & ask. Keep claims within your data. One-pager: problem, product, proof, ask.

### T-12.7 Data room folder `business/dataroom/`
README · architecture diagram · licences and third-party notices · security notes · evaluation report + raw data · demo link · metrics sheet · roadmap · team ownership note · legal notes · list of dependencies (SBOM).

### T-12.8 Outreach and next steps
List 20 targets: college incubation cell, startup programmes/competitions, open-source grant programmes, relevant developer communities, small dev-tool companies for partnership/feedback. Send 5 emails today. Plan 30/60/90 days: users, feedback, v0.2 features (Pro: sync, team quotas, analytics), metrics to hit before any sale/funding conversation.

### T-12.9 Retrospective
`docs/retro_day12.md`: what worked, what to cut, top 10 backlog items, score vs the scorecard.

## 3. Acceptance
- [ ] v0.1.0 tagged; downloads verified from a clean machine
- [ ] Docs site live; 5 trial users completed install (record times)
- [ ] Demo video published; preprint submitted or ready
- [ ] Deck, one-pager, data room, outreach list complete
- [ ] Limitations and security pages published

## 4. Time budget
Docs 2.5h · trial users 1.5h · demo 1h · release 1h · preprint 1.5h · deck/dataroom 1h · outreach 0.5h · ritual 0.5h.

## 5. Cut rules and risks
- Cut order: Zenodo/arXiv submission (do tomorrow) → polished video (use a clean screen recording) → extra docs pages.
- Never cut: release, docs quickstart, honest limitations, trial users.
- Risk: claims exceeding evidence. Every public claim links to a table or fixture.

## 6. After Day 12 (30/60/90)
- 30 days: reach first 100 installs, fix top issues, publish v0.2 with VS Code marketplace listing and Windows/macOS testing.
- 60 days: Pro prototype (sync/team quotas), partnership conversations, workshop paper submission.
- 90 days: decide path: grow open-source community, seek small grant/incubation, or package for acquisition conversations backed by traction metrics.
