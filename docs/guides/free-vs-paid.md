# Free vs paid

Ops is free-first. It prefers models you can use without spending, and it never rotates
accounts, pools keys, or evades provider limits.

## Modes

- **`free_only`** (default): paid models are never called.
- **`ask_before_paid`**: a paid call needs a request with `allow_paid: true` plus explicit session
  consent, and still respects the daily cap.
- **`paid_allowed`**: paid calls do not need per-session consent, but the daily cap still applies.

The default daily cap is `0`, so zero cap means no paid spend in any mode. `free_only` refuses
consent entirely, and mode changes are refused while a run is active.

Inspect and change the gate locally:

```bash
ops gate status
ops gate consent demo-session
ops gate estimate mock/strong --prompt-tokens 1000 --completion-tokens 300
```

The gate state persists in `.ops/gate.json`.

## What "estimate" means

Every ETA, exhaustion forecast, cost estimate, and savings number is labelled `is_estimate`.
They are heuristics, not calibrated probabilities. Treat them as planning aids.

## What Ops will not do

- No account rotation or key sharing to get more quota.
- No reselling or proxying provider quota.
- No use of provider keys you do not own.

## Related

- [Providers](providers.html) for configuration and sourced limits.
- [Privacy](privacy.html) for local-only routing.
- [Limitations](limitations.html) for the honest evidence status.
