# ADR-0002: Hybrid frontend (vanilla Studio + React app)

- **Status:** Accepted
- **Date:** 2026-12-05

## Context

The current Studio (`web/studio`) is a working vanilla ES-module SPA with hash routing, SSE live
updates, and six themes (default Obsidian). The target program calls for a modern React app with
Monaco, but replacing Studio outright risks regressions and blocks incremental delivery.

## Decision

Run a **hybrid** frontend. Keep the vanilla Studio at `/app` as the working surface. Build the new
React app in `apps/web` (Vite + React + TypeScript + Tailwind + Monaco) at `/next` until it reaches
route and behaviour parity; then make it primary and retire Studio only after a parity review.

## Consequences

- Both frontends consume shared typed contracts (`packages/contracts`).
- Design tokens are the single source of truth for both (ADR-0008).
- Temporary duplication of shell/routing until parity; track via the route-parity checklist.
- No user is stranded: the stable Studio remains available throughout.

## Alternatives considered

- **Replace Studio in one step:** rejected — regression risk, violates evolve-not-rewrite.
- **Stay vanilla only:** rejected — misses the program's React/Monaco/parity goals.

## Evidence

`web/studio/app.js` (`ROUTE_TITLES`), `web/studio/views.js` (`NAV`), `docs/product/roadmap.md` P03–P04.
