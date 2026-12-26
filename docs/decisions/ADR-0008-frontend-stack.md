# ADR-0008: Frontend stack — React/Vite/TS/Tailwind/Monaco with shared tokens

- **Status:** Accepted
- **Date:** 2026-12-05

## Context

The target program specifies a modern React application with a design system, Monaco editor,
keyboard-first navigation, and light/dark/high-contrast themes defaulting to dark. The existing
Studio uses six themes with Obsidian as the default.

## Decision

Build `apps/web` with **React + Vite + TypeScript + Tailwind**, using design tokens generated from a
single source and mirrored into Tailwind. Use **Monaco** for editing, React Router for routes, and
TanStack Query for server state where useful. Keep Obsidian as the default theme. Share types via
`packages/contracts`. Studio and React share token values during the hybrid period (ADR-0002).

## Consequences

- Component-level tests (Vitest/RTL) plus E2E later; no horizontal overflow at target widths.
- Accessibility (focus, labels, reduced motion) is part of the definition of done.
- Two frontends share tokens/contracts, avoiding visual/type drift.
- Bundle size and Monaco loading must be managed (lazy load).

## Alternatives considered

- **Next.js:** rejected for MVP — SSR adds complexity with no current need for a local app.
- **Stay vanilla only:** rejected — see ADR-0002.

## Evidence

`web/studio/styles.css` themes, `web/studio/views.js` `NAV`, `docs/product/roadmap.md` P03–P04,
`apps/web/src/components/ui.tsx`, `apps/web/src/lib/theme.tsx`, `scripts/a11y_check.mjs`,
`docs/product/route-parity.md`.
