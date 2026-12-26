# Day 11 inputs — evaluation, analytics, hardening

Defaults inferred from the current Data Hub catalogue and the Day 7 scenarios. Replace any row marked `UNKNOWN` before running final experiments, and write `eval/PREREGISTRATION.md` before looking at results.

## Model pool (target 5–8)

| Slot | Candidate | Source | Status |
|---|---|---|---|
| Local 1 | Ollama model on this host | local | UNKNOWN — no Ollama model pulled yet |
| Local 2 | second local model or `mock` control | local | UNKNOWN |
| Free hosted 1 | OpenCode Zen free model | provider account | UNKNOWN — no key/account |
| Free hosted 2 | second Zen free model | provider account | UNKNOWN |
| Free hosted 3 | provider with sourced free tier | Data Hub | catalogue may have no models until refresh |
| Free hosted 4 (optional) | another sourced free tier | Data Hub | optional |
| Paid reference (optional) | one cheap reference model | user budget | default: do not spend; record as `UNKNOWN` |

`ops models list` currently returns an empty catalogue until a live provider refresh or fixture ingest runs. Use mock providers for pipeline tests, then replace with real models for the live comparison.

## Quota budgets to simulate

- 25 requests/day
- 50 requests/day
- 100 requests/day
- 200 requests/day

Runs should spread across the day to respect rolling windows; record reset semantics per provider. Numeric provider limits remain `UNKNOWN` until sourced.

## Primary metric and target (pre-register)

- Primary: tasks completed per quota budget (pass/fail against hidden tests).
- Secondary: time-to-complete including waiting, escalation count, switching cost, ETA error, calibration.
- Target: decide before results. Suggested placeholder: **+20% tasks completed at the same quota versus best-single**, with no increase in deadline misses. This is a placeholder, not a result.
- Statistics: bootstrap 95% CIs, paired McNemar for pass/fail, Wilcoxon for continuous metrics, effect sizes; seed every simulator run.

## Deadline scenarios

Reuse the three realistic Day 7 scenarios (task text, deadline, available quota). If those are still synthetic, label them synthetic in every figure caption. No new real scenarios were supplied.

## Live comparison

- Planned n: 10–20 tasks.
- Arms: Ops full, fallback-on-429, best single model.
- Record provider limits, dates, rescues, waiting time, and completion before deadline.
- Live provider accounts, keys, and paid budget: `UNKNOWN`. Do not spend without explicit approval.

## Security and chaos inputs

- Secret scanning already runs via gitleaks in CI; add dependency audits from the release workflow to the main CI if not already present.
- Fuzz corpus for uploads, verifier escape cases, SSRF provider URLs, and `/v1/ops/*` authz tests are not yet authored.
- Chaos cases: kill gateway mid-step, corrupt provider response, infinite stream, clock jump, disk full, DB locked, 429 storm.
- Remote gate exists for non-loopback binds; re-test it under load and with the proxy/tunnel chosen by the user.

## Open unknowns

- Real model identifiers and account readiness.
- Account-specific numeric limits and reset windows.
- Whether to spend on a paid reference model.
- Real (non-synthetic) evaluation tasks and hidden tests.
- Clean Windows/macOS/Android test hosts carried over from Day 10.
