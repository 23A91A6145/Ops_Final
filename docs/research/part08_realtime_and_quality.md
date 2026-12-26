# PART_08 realtime updates and quality research

Date: 2026-12-02. Scope: SSE live dashboard, polling fallback, estimate labels, XSS-safe rendering, accessibility, and the offline quality gap.

## Verified sources

| Topic | URL | Use |
|---|---|---|
| WHATWG server-sent events | https://html.spec.whatwg.org/multipage/server-sent-events.html | Event stream format, `data:`, `id:`, reconnect semantics. |
| MDN: `EventSource` | https://developer.mozilla.org/en-US/docs/Web/API/EventSource | Browser client, automatic reconnect, no custom headers. |
| MDN: `StreamingResponse`/Fetch streams | https://developer.mozilla.org/en-US/docs/Web/API/Streams_API | Incremental response handling background. |
| Starlette responses | https://www.starlette.io/responses/#streamingresponse | `StreamingResponse` media type and async generator. |
| WCAG 2.2 | https://www.w3.org/WAI/WCAG22/quickref/ | Status messages, focus, contrast, and keyboard access. |
| WAI-ARIA live regions | https://www.w3.org/WAI/ARIA/apg/patterns/alert/ | Announcing updates without stealing focus. |
| MDN: `prefers-reduced-motion` | https://developer.mozilla.org/en-US/docs/Web/CSS/@media/prefers-reduced-motion | Avoiding unnecessary animation. |
| OWASP XSS prevention | https://cheatsheetseries.owasp.org/cheatsheets/Cross_Site_Scripting_Prevention_Cheat_Sheet.html | Escaping dynamic values. |
| Lighthouse accessibility | https://developer.chrome.com/docs/lighthouse/accessibility/scoring/ | Planned quality measurement. |
| Playwright | https://playwright.dev/docs/intro | Planned browser end-to-end tests. |

Local anchors: `src/ops/gateway/studio.py`; `src/ops/gateway/routes.py`; `web/studio/api.js`; `web/studio/app.js`; `web/studio/lib.js`; `tests/unit/test_part08_studio.py`.

## SSE contract

`GET /v1/ops/events` requires a session. It returns `text/event-stream` from a manual async generator, not an `EventSourceResponse` dependency. Each event has an `id:` based on epoch milliseconds and one `data:` JSON object:

```json
{
  "type": "snapshot",
  "at": "2026-12-02T12:00:00+00:00",
  "data": {
    "mode": "free_only",
    "gate": {"spent_today_usd": 0.0, "daily_cap_usd": 0.0},
    "quotas": [],
    "forecasts": [],
    "decisions": [],
    "agent_events": [],
    "is_estimate": true
  }
}
```

`?once=1` emits one snapshot and closes, which keeps tests and CLI probes deterministic. The default interval is one second, configurable through `studio.event_interval_seconds`. The stream stops when the client disconnects. No prompt text or key material is included.

SSE was chosen over WebSocket because the dashboard needs one-way server-to-client updates, SSE reconnects automatically in the browser, and Starlette can stream it without a new dependency. The client derives alerts from the snapshot and can refresh the full dashboard when the route is active.

## Polling fallback

`EventSource` may be unavailable or disconnected. The dashboard keeps a manual Refresh button, every load calls the dashboard endpoint, and the SSE error handler stays quiet rather than blocking the UI. A future improvement is an explicit exponential-backoff poll timer; today the fallback is manual refresh plus the next page load.

EventSource cannot attach the `X-Ops-CSRF` header, but the stream is authenticated by the HttpOnly session cookie and is read-only. This is why the SSE route is a GET and does not mutate state.

## Estimate and alert rules

- Every plan, forecast, savings, calibration, and report number is labelled `is_estimate`.
- The plan view uses two progress bars for p50 and p90 relative to now and the deadline; it does not turn the midpoint into a promise.
- Alerts cover quota exhausted, quota above 80%, forecast exhaustion with probability at least 0.5, non-free gate mode, and incomplete onboarding.
- The dashboard footer repeats that timing, ETA, forecast, and savings values are estimates.
- The reports view shows stale provenance rather than hiding it.

## XSS and data handling

Views are template strings. Every dynamic value passes through `escapeHtml()` before interpolation; numeric formatting helpers coerce values and return safe defaults. There is no `innerHTML` of provider keys, upload content, model output, or user task text. The CSP blocks remote scripts and framing in depth. Keys are submitted with `type="password"` and never rendered back.

## Accessibility and responsiveness

The shell has a skip link, a main landmark, labelled controls, `aria-current` navigation, semantic tables, a polite live region, keyboard-operable buttons, and a one-column layout below 900 px. The theme uses CSS variables and respects `localStorage` only for the non-sensitive display preference. Browser-default focus outlines are retained.

## Quality gap

The PART_08 acceptance list asks for a Playwright onboarding-to-decision flow and Lighthouse accessibility >= 90. Neither was executed: the environment is offline and no browser harness is installed, and adding Playwright would add a dependency outside the current scope. API-level coverage is strong:

- Auth, CSRF, lockout, onboarding, dashboard, settings, actions, reports, SSE, static serving, and auth-disabled behaviour are covered by `tests/unit/test_part08_studio.py` and `tests/unit/test_part08_auth.py`.
- Helper logic is covered by `web/studio/tests/lib.test.js`.
- JavaScript files pass `node --check`; the Python suite, Ruff, mypy, and pre-commit are green.

Next quality pass should add Playwright with a mocked gateway, run Lighthouse against the local Studio, fix the top five findings, and capture 1440 px plus mobile screenshots for the pitch deck.

## UNKNOWN / open decisions

- Real browser support matrix, screen-reader behaviour, and Lighthouse scores remain unmeasured.
- Live provider events are not exercised; agent events are read from the local orchestrator history.
- Polling backoff and visibility-aware pausing are not implemented yet.
- Desktop and mobile shells are PART_09/PART_10 work, not PART_08.
