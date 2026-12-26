# Progress — P03 scaffold

- **Date:** 2026-12-05
- **Stage:** P03 — clean monorepo scaffold
- **Status:** Implemented locally; review gate pending

## What changed

### Workspace and packages
- Root `package.json` (npm workspaces), `tsconfig.base.json`, `package-lock.json`.
- `packages/contracts` — typed API/domain contracts, route + theme metadata.
- `packages/shared` — design tokens for six themes, theme application/cycles, formatters.
- `packages/sdk` — typed client with cookie credentials, CSRF capture, typed errors, SSE helper.

### React app (`apps/web`)
- Vite + React + TypeScript + Tailwind, base `/next/`.
- Routes: home, mission, session, quota, models, router, planner, insights, extensions,
  settings, onboarding, fallback.
- Working Home (auth status + gateway version), Settings (theme selection), and honest
  "coming in stage X" pages for features owned by later stages.
- Theme provider persists `ops.theme`; Obsidian remains the default.
- Tests: 9 (shared tokens/format, SDK CSRF/errors, shell render).

### Dev and delivery
- `scripts/setup.sh`, `dev.sh`, `test.sh`, `lint.sh`, `build.sh`.
- `infra/README.md` and optional `infra/compose/postgres.yml` (not used until P06).
- CI `web` job: `npm ci`, typecheck, lint, tests, build, upload artifact.
- Gateway mounts a built React app at `/next` when `apps/web/dist` exists; CSP covers `/next`.

## Verification (executed locally)

```text
npm run typecheck                 pass (all workspaces)
npm run lint                      pass (0 errors, 0 warnings)
npm run test                      pass — 3 files, 9 tests
npm run build:web                 pass — dist/index.html + JS/CSS
npm ci                            pass — lockfile installs workspaces
pytest -o addopts="" -q           pass — 288
GET /next/ (mock gateway)         200 — title "Ops Studio", CSP applied
headless Chrome /next/           rendered nav, version, scaffold status
GET /next/settings (deep link)    200 — SPA fallback
bash scripts/dev.sh               gateway + Vite started, then cleaned up
```

## Deviations and limits

- No Monaco yet; it belongs to P04 per the roadmap.
- Contracts are TypeScript types only; runtime schema validation arrives with the P06 façade.
- Built `/next` is served by the gateway only when `apps/web/dist` exists; source archives do not
  include it until release packaging is updated (P14).
- Auth UI remains in the classic Studio until P05; the React Home only reads status.
- CI was updated but not executed on GitHub from this environment.

## Next

P04: design system and parity shell (tokens → Tailwind, components, command palette, route parity
checklist, Monaco), then a11y/overflow checks.
