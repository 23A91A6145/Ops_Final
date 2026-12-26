# Known limitations

These are the limitations that matter when reading the Day 11 results or deciding whether
Ops is ready for a live trial. They are intentionally conservative.

## Evaluation evidence

- **Synthetic only.** The current outcome matrix, replay, tables, figures, and report use
  deterministic mock models. They validate the pipeline and statistics, not real model
  quality. Do not cite them as a benchmark win or a product claim.
- **No live provider comparison.** The planned 10-20 live tasks across real free tiers were
  not run because no model pool, provider accounts, keys, or paid-reference budget were
  supplied. Provider limits and reset windows remain `UNKNOWN` until sourced.
- **Thirty local tasks.** The frozen suite has 30 locally authored tasks with hidden tests,
  not the optional 30-40 plus public-benchmark subset. Public-benchmark tasks were not added,
  so external validity is limited.
- **No win demonstrated.** In the synthetic matrix, Ops full did not beat best-single at the
  100-request budget; both saturated at 1.000. At 25 requests/day Ops was lower
  (0.700 vs 0.900, relative -22.2%). This is an honest no-win result for the pre-registered
  target, on synthetic data.
- **Replay is task-level.** It does not reproduce provider drift, prompt-specific failures,
  time-of-day contention, or exact quota-reset semantics. Time-to-complete and switching
  costs are approximations.
- **Small samples.** Thirty tasks and three repeats are enough for a pipeline check, not for
  precise estimates about real coding work. Confidence intervals can be wide or degenerate
  when outcomes saturate.
- **No dated live captures.** Every generated artifact is labelled synthetic; no live matrix
  rows, dates, provider limits, or account-specific observations exist yet.

## Product and operations

- **Provider changes.** Free tiers, models, endpoints, headers, and limits change without
  notice. Configuration validation rejects obvious SSRF and malformed URLs, but cannot
  guarantee that a provider will keep its published behaviour.
- **Small/local models.** Local models may be slower or weaker on multi-file edits. CPU-only
  inference can dominate latency and memory; the performance numbers in this repo are for
  the mock gateway process, not for running a local model.
- **Forecasts and savings are estimates.** ETA, exhaustion forecasts, cost savings, and
  time saved are labelled `is_estimate`; they are heuristics, not calibrated probabilities.
- **Task-level routing.** Ops routes requests, not whole repositories. Very long agent runs
  can still lose context, and handoff/compaction quality depends on the configured caps.
- **Analytics UI coverage.** The analytics route, opt-in export preview, redaction, and
  authorization are covered by API tests. The Studio Analytics screen was not exercised in
  a real browser or with a screen reader in this offline session.
- **Security scope.** Local hardening added SSRF validation, verifier path-traversal checks,
  Studio security headers, a request-body limit, and analytics auth/CSRF/redaction tests.
  This was not an external penetration test; no claim of complete security coverage is made.
- **Chaos coverage.** The chaos tests cover corrupt decision logs, a 429 storm, and resumable
  matrix rows. A live kill-mid-step, clock jump, disk-full, or DB-lock run on a production
  host was not performed.

## Packaging and platforms

- **Unsigned builds.** macOS and Windows artifacts, when built by the release workflow, are
  unsigned unless signing credentials are supplied. Tauri/mobile native runs remain
  host-dependent.
- **No clean-container rerun.** Day 10 verification used a temporary prefix on this host;
  no fresh Ubuntu container/VM, Windows/macOS runner, or Android device was available.
- **No PyInstaller build here.** The local Linux artifact is a source archive; the bundled
  path is exercised by CI but not by this session.
- **Browser/device testing.** No Lighthouse, Playwright, mobile install, or real accessibility
  measurement was completed.

## Process

- **No commit.** Changes remain uncommitted because the user did not explicitly request a
  commit.
- **Amended preregistration.** The preregistration was corrected from 36 to the actual 30
  tasks after the suite was frozen; the amendment log records the change and the current
  suite hash.
