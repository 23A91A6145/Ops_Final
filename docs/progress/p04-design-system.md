# Progress — P04 design system and parity shell

- **Date:** 2026-12-05
- **Stage:** P04 — design system + parity shell
- **Status:** Implemented locally; P04/P05 gate passed (`P04_P05_GATE.md`)

## What changed

### Tokens and appearance
- `packages/shared`: accent names, density, motion preference, `ACCENTS`, `appearanceVariables`,
  `applyAppearance`, and `normalize*` helpers. Six themes keep Obsidian as default.
- `apps/web`: `ThemeProvider` persists `ops.theme`, `ops.accent`, `ops.density`, `ops.motion`;
  storage helpers live in `lib/appearance-storage.ts` so the provider module only exports components.
- `styles.css`: density spacing and reduced-motion rules driven by `data-*` attributes.

### Design system and shell
- `components/ui.tsx`: Button, Kbd, Badge, Card, PageHeader, Stat, Field, TextInput, TextArea,
  Select, Tabs, Spinner, EmptyState, Callout.
- `components/Layout.tsx`: grouped sidebar matching classic navigation, mobile drawer dialog,
  theme cycling, signed-in badge, skip link.
- `components/CommandPalette.tsx`: portal dialog, combobox/listbox semantics with roving
  `aria-activedescendant`, arrow/Enter/Escape handling, focus restore; mounts fresh per open so
  query state resets without effects.
- `lib/commands.ts`: scored route/theme/accent/density commands.
- `components/MonacoEditor.tsx` + `lib/monaco.ts`: lazy Monaco with locally bundled editor,
  TypeScript, and JSON workers (`monaco-editor/.../…worker?worker` export paths).
- `pages/SessionPage.tsx`: scratchpad (Monaco, localStorage), read-only tasks and checkpoints.
- `pages/SettingsPage.tsx`: theme, accent, density, motion controls.
- `pages/HomePage.tsx`: shell status, gateway/session cards, palette hint.

### Verification tooling
- `scripts/a11y_check.mjs`: Chrome DevTools Protocol runner that starts a Vite preview, injects
  local `axe-core`, audits every route at 360/768/1280/1440 px, checks document overflow, and opens
  the command palette once. Writes `build/a11y/report.json`.
- Root script `npm run test:a11y`; CI `web` job runs it after `npm run build:web`.

## Verification (executed locally)

```text
npm run typecheck                 pass (all workspaces)
npm run lint                      pass (0 errors, 0 warnings)
npm run test -w @ops/web          pass — 4 files, 20 tests
npm run build:web                 pass — Monaco chunks lazy-split
npm run test:a11y                 pass — 46 page/width combos, 0 axe violations, 0 overflow
pytest -o addopts="" -q           pass — 298
node --test web/studio/tests/*.js pass — 27
```

## Fixes made during the stage

- New `react-hooks` v6 `set-state-in-effect` errors: removed reset effects by remounting the
  palette, clamping selection during render, and closing mobile navigation from handlers.
- Monaco 0.58 export map: worker imports use `monaco-editor/<worker path>?worker`, not
  `monaco-editor/esm/vs/...`; CSS/HTML workers are not imported because the app only edits
  TypeScript/JavaScript/JSON plus basic-language files.
- A11y audit findings: removed accessible names that hid visible brand/menu/search text, and scoped
  axe/overflow checks away from Monaco's generated line-number DOM (the editor sets its own
  internal overflow and contrast).

## Deviations and limits

- Monaco adds a large lazy chunk (~4.1 MB) and a 7 MB TypeScript worker, loaded only on the Session
  scratchpad. Further trimming can use `editor.api` plus selected language contributions if needed.
- **Superseded 2026-12-20:** later-stage React routes are now service-backed; the original snapshot
  noted that those pages were honest stubs with working implementations only in classic Studio.
  See `docs/product/route-parity.md` and `docs/architecture/current-state.md`.
- The a11y runner requires Chrome/Chromium; CI uses the preinstalled browser and `CHROME_BIN` can
  override the path.
- CI was updated but not executed on GitHub from this environment.

## Next

P05: authentication, roles, and workspace isolation. P04/P05 gate passed locally; P06 is the next stage after acknowledgment.
