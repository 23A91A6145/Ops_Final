# Day 12 retrospective

## What worked

- A reproducible, dependency-free docs-site builder that turns existing Markdown into a static
  site and a download page from `web/site/downloads.json`, deployed by a standard GitHub Pages
  workflow.
- The PART_11 harness made honest reporting easy: the no-win result is stated in the report,
  limitations, conclusion, paper, pitch, and one-pager without rewriting numbers.
- Packaging artifacts from earlier parts made the release and data-room material concrete
  (checksums, download manifest, SBOM/audit described in the release workflow).
- Writing the paper from the actual outline plus `[CITE]` markers avoided invented citations.

## What to cut or defer

- Real trial users, the demo video, arXiv/Zenodo submission, and public posting — all need
  external accounts, consent, and real people. They are prepared as material, not executed.
- A tagged v0.1.0 release needs explicit approval; no commit or tag was created here.
- Extra docs pages beyond the required set (a full API tutorial, per-provider walkthroughs) can
  wait for real user questions.

## Top 10 backlog

1. Run the live 10–20 task comparison and publish the result honestly.
2. Recruit 5 trial users; record install time, first-task success, and quotes.
3. Record and caption the 2–3 minute demo.
4. Tag and publish v0.1.0 from a clean machine; verify checksums.
5. Verify every `[CITE]` marker; mint a Zenodo DOI; submit the preprint.
6. Enable GitHub Pages and confirm the deployed site.
7. Fill the team ownership split and confirm the IP position.
8. Add a public-benchmark subset and report the selection rule.
9. Browser-test the Studio analytics screen and accessibility basics.
10. Harden Windows/macOS packaging on real hardware; keep "experimental" labels until verified.

## Scorecard (honest self-assessment)

| Dimension | Weight | Day-12 target | Self-score | Note |
|---|---:|---:|---:|---|
| Core reliability (handoff, quota, verifier) | 25% | 8 | 8 | Implemented and tested on mocks |
| Product completeness (apps, UX, onboarding) | 20% | 7.5 | 7 | Source/shells done; native/browser runs incomplete |
| Intelligence (router, planner, forecasts) | 15% | 7.5 | 7 | Built; live calibration missing |
| Evaluation rigor and data | 15% | 8 | 6.5 | Strong harness; synthetic only, no win |
| Security/privacy/ToS | 10% | 8 | 7 | Local hardening; no external audit |
| Launch assets and business readiness | 15% | 7.5 | 6 | Docs/deck/dataroom done; no users, video, or DOI |
| **Weighted overall** | 100% | ~7.8–8.2 | **~7.1** | Credible beta, not proven |

The gap to target is mostly external evidence (users, live study, published demo), not code.
That is the correct next investment.

## Lesson

The strongest asset is not a claimed win; it is a system that is runnable, measurable, and
honest about what it has not shown. Protect that honesty in every public post.
