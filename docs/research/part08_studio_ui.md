# PART_08 Studio UI and static-serving research

Date: 2026-12-02. Scope: zero-build web Studio, FastAPI static serving, SPA routing, API client, and honest estimate rendering. Offline/mock-only.

## Verified sources

| Topic | URL | Use |
|---|---|---|
| WHATWG HTML: modules | https://html.spec.whatwg.org/multipage/webappapis.html#integration-with-the-javascript-module-system | Native ES modules without a bundler. |
| MDN: `fetch` credentials | https://developer.mozilla.org/en-US/docs/Web/API/RequestInit#credentials | Same-origin cookie auth. |
| MDN: `URLSearchParams` / `Intl` | https://developer.mozilla.org/en-US/docs/Web/JavaScript/Reference/Global_Objects/Intl/DateTimeFormat | Locale-safe dates and numbers. |
| Starlette StaticFiles | https://www.starlette.io/staticfiles/ | Mounting `/app` and `html=True`. |
| FastAPI static files | https://fastapi.tiangolo.com/tutorial/static-files/ | Serving a directory from the gateway. |
| MDN: history API | https://developer.mozilla.org/en-US/docs/Web/API/History_API | Client-side route updates without reload. |
| OWASP XSS prevention | https://cheatsheetseries.owasp.org/cheatsheets/Cross_Site_Scripting_Prevention_Cheat_Sheet.html | Escaping every interpolated value. |
| MDN: CSP | https://developer.mozilla.org/en-US/docs/Web/HTTP/CSP | Restricting scripts, styles, frames, and connections. |
| WCAG 2.2 quick reference | https://www.w3.org/WAI/WCAG22/quickref/ | Labels, focus, landmarks, and target size checks. |
| MDN: `aria-current` | https://developer.mozilla.org/en-US/docs/Web/Accessibility/ARIA/Attributes/aria-current | Active navigation state. |

Local anchors: `src/ops/gateway/app.py`; `web/studio/index.html`; `web/studio/app.js`; `web/studio/lib.js`; `web/studio/api.js`; `web/studio/state.js`; `web/studio/styles.css`; `tests/unit/test_part08_studio.py`.

## Why zero-build ES modules

PART_08 allows plain HTML plus small JS modules when time is short. A Vite/React build adds Node tooling, lockfiles, source maps, and a bundle step to a local Python product. The zero-build choice keeps deployment to one FastAPI process and makes the UI inspectable after `pip install`.

Trade-offs:

- No component framework, so views are template strings and event binding is explicit.
- No TypeScript build, so helpers are tested with `node --test` and checked with `node --check`.
- No minification or code splitting; acceptable for a local, loopback-only app.
- No remote CDN, fonts, or analytics; the CSP can remain strict.

## Serving model

`create_app()` mounts `web/studio` at `/app` only when `studio.enabled` is true and `index.html` exists. `StudioStaticFiles` extends Starlette `StaticFiles` so an unknown non-asset path such as `/app/dashboard` returns `index.html`. Asset-like paths still 404 rather than silently returning HTML.

`GET /` redirects with `307` to `/app/`. The rest of the OpenAI-compatible API stays at `/v1`, so an agent and the Studio share one origin and one cookie jar.

Security headers are set for every response: `X-Content-Type-Options: nosniff`, `Referrer-Policy: same-origin`, and `X-Frame-Options: DENY`. `/app` responses add a CSP of `default-src 'self'`, self-only connect/script/style/image sources, `data:` images, `'unsafe-inline'` styles for the small template styles, and `frame-ancestors 'none'`. Inline event handlers are not used.

## State and rendering

`state.js` holds one mutable client store, bootstraps auth status, restores session CSRF, loads dashboard/settings/onboarding, and applies the saved theme. `app.js` renders the active route into `#app`, then rebinds events. `lib.js` contains pure helpers for percentages, durations, currency, confidence, risk, alerts, and plan bars; these are unit-tested without a DOM.

Routes implemented: `/onboarding`, `/dashboard`, `/tasks`, `/tasks/:id` (list/detail data available through the API, shown in the task table), `/plan`, `/providers`, `/reports`, `/settings`. Navigation is a set of buttons with `aria-current="page"`, not anchor links, so no full reload occurs.

`api.js` wraps `fetch`, sets `Accept`, sends JSON bodies, attaches `X-Ops-CSRF` for mutating requests, uses `credentials: "same-origin"`, parses OpenAI-shaped errors, and turns network failures into a clear “is `ops serve` running?” message. It never places credentials in URLs or local storage.

## Honest estimates

The plan view renders a visible `is_estimate` badge, p50/p90 ETA, a two-bar relative timeline, schedule rows, risk severity chips, confidence label, paid-step warning, and at-risk options. The reports view labels savings, calibration, and forecasts as estimates and shows stale provenance. The dashboard labels decisions, quota resets, and forecasts as estimates.

The UI does not promise completion. It says “Estimate: p50 / p90 shown,” marks infeasible plans “At risk,” and keeps paid approval on the dashboard rather than hiding it inside a plan result.

## Key and text safety

- Keys are submitted only to the local settings endpoint, stored by the existing secret store, and never returned. The provider table shows only `set`/`missing`.
- User-controlled text is escaped with `escapeHtml()` before insertion into template strings. Model ids and provider names are treated as untrusted display data.
- Secret values are never placed in query strings, local storage, logs, or the DOM.
- Uploaded files, plan text, and provider output remain data, not instructions.

## Accessibility and responsive behaviour

The shell includes a skip link, labelled form controls, a polite live region (`aria-live="polite"`), keyboard-operable buttons, visible browser focus rings, table headers, and a responsive one-column layout below 900 px. The theme respects a saved light/dark choice and uses CSS variables only.

Not yet measured: Lighthouse accessibility and performance scores, and a real Playwright browser run. The offline environment has no browser harness; API-level end-to-end coverage is in `tests/unit/test_part08_studio.py`. These measurements remain a PART_08 acceptance gap.

## Cut scope

Reports use tables and JSON blocks rather than charts; the task screen focuses on creation and visibility, while uploads and agent runs stay on the documented API. These follow the PART_08 cut order (charts first, Data Hub view second) and keep the never-cut onboarding, dashboard, key safety, and auth basics intact.
