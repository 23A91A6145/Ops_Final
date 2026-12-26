# Day 08 inputs — Web application (Studio)

Generated from `plan/PART_08.md`, the PART_07 API contract, and the offline/mock-only constraint. These are defaults, not user-verified design inputs. Replace them with real brand, copy, and user stories before building the final UI.

## Brand defaults

- Product name: **Ops**.
- Logo text mark: `OPS/` in a monospace font.
- Tagline: **Never stall at a free limit.**
- Primary colour: `#1F6FEB` (trust blue).
- Accent colour: `#F5A524` (attention amber, used only for at-risk states).
- Background: `#0D1117` dark and `#FFFFFF` light.
- Text: `#E6EDF3` dark and `#1F2328` light.
- Fonts: system UI stack; monospace stack for model ids and token counts.
- No external CDNs, remote fonts, or tracking scripts.

## Six screens

| # | Screen | Route | Primary purpose |
|---:|---|---|---|
| 1 | Onboarding | `/onboarding` | Choose `free_only`/`ask_before_paid`, add provider keys, optional Ollama pull, connect agent, run 60-second mock self-test. |
| 2 | Dashboard | `/dashboard` | Live status: current model and why, quota bars, reset times, ETA p50/p90, confidence, step progress, alerts, last 20 decisions, action buttons. |
| 3 | Task | `/tasks/:id` | Submit task text/deadline/uploads, privacy toggle, mode, Plan, Run, live log, artifacts, copy-to-agent. |
| 4 | Plan | `/plan` | Render `POST /v1/ops/plan` schedule table, ETA bar, confidence, risk chips, paid approval prompt, and at-risk options. |
| 5 | Providers and keys | `/providers` | Provider status, models, limits with `verified_on`, training badges, test button, masked key set/replace/delete, enable/disable. |
| 6 | Settings and reports | `/settings`, `/reports` | Modes, caps, privacy patterns, theme, telemetry opt-in, savings report, calibration chart, forecast chart, provenance table. |

## Ten short UI texts

1. `Never stall at a free limit.`
2. `Plan before you run.`
3. `Estimate: p50 / p90 shown.`
4. `No quota left before reset.`
5. `Paid step needs your approval.`
6. `Private mode keeps this local.`
7. `Provider policy unverified.`
8. `Task at risk — choose an option.`
9. `Keys are stored once and never shown again.`
10. `All decisions are explainable.`

## Three user stories

1. As a student with free accounts only, I want to enter a task and deadline and see whether it fits before I start, so I do not get stuck at 2 a.m.
2. As a developer working on private code, I want unsafe training-policy providers removed automatically, so I do not have to memorise every provider's terms.
3. As a solo founder watching costs, I want a savings report and a daily cap with explicit consent, so I can try a paid model without surprises.

## API surfaces for Day 8

- `POST /v1/ops/plan`: plan table, ETA bar, confidence, risks, paid approval, options.
- `GET /v1/ops/forecast`: quota forecast chart and alerts.
- `GET /v1/ops/gate`, `POST /v1/ops/gate/consent`, `POST /v1/ops/gate/estimate`: cap and approval UI.
- `GET /v1/ops/private`: training badges, path classification, banners.
- `GET /v1/ops/savings`: savings and forecast accuracy.
- `POST /v1/chat/completions`: normal task execution and decision metadata.

All estimates must display `is_estimate` as a visible label, not just a JSON field.
