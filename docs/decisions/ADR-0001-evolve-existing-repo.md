# ADR-0001: Evolve the existing repository

- **Status:** Accepted
- **Date:** 2026-12-05
- **Deciders:** User + engineering

## Context

`/home/cherry/Ops/ops` already contains a working Python gateway, CLI, vanilla Studio, VS Code
extension, Tauri desktop shell, and a large test suite (pytest 288, Studio 27, VS Code 6). The
15-prompt program describes a much larger product. A clean rewrite would discard working,
tested behaviour and history.

## Decision

Evolve the existing repository in place. Add new packages/apps alongside current code. Preserve
working code and tests; refactor behind stable boundaries. Do not delete or rewrite functioning
modules, and do not create a parallel duplicate implementation.

## Consequences

- Existing behaviour and tests remain the regression baseline.
- New frontend/back-end pieces are additive (ADR-0002, ADR-0007).
- Some legacy inconsistencies (raw `sqlite3`, no tenancy columns) are migrated incrementally
  (ADR-0003) rather than reset.

## Alternatives considered

- **Clean rebuild:** rejected — high risk, loses tested behaviour, violates "don't rebuild".
- **Fork with new structure:** rejected — duplicates maintenance and breaks existing surfaces.

## Evidence

`src/ops/**`, `web/studio/**`, `extensions/vscode/**`, `desktop/**`, test suites, `AGENTS.md`.
