# Day 09 conclusion — installable surfaces around the same local gateway

Ops now has a managed gateway service, a diagnostic/update path, a Tauri desktop shell, and a VS Code extension. All of them talk to the same local OpenAI-compatible gateway; none of them moves provider keys out of the Python process.

## What works

- `ops start|stop|status|logs` supervises the gateway with a JSON pid file, `/proc` command verification, port-conflict detection, size-based log rotation, a `/healthz` startup probe, and SIGTERM→SIGKILL shutdown. This was exercised live on a mock gateway (`start --mock --port 18879` → healthy → status → stop).
- `ops doctor` checks Python, config, service state, port, keyring, disk, providers, limits, and clock. `--preview` lists the result and bundle files before writing; `--bundle` writes a 0600 zip with redacted config, logs, service metadata, versions, and a manifest. A live run produced a 7-file bundle.
- `ops version --json` reports commit/build date from CI environment or local git. `ops update --check` uses the public GitHub Releases API with ETag caching and never downloads automatically.
- `ops completion bash|zsh|fish` emits static completion scripts. `ops purge` has explicit targets, `--dry-run`, and `--yes`.
- The Tauri shell has a main window, tray menu, Start/Stop controls, start-at-login switch, deep links, single-instance forwarding, switch/limit notifications, and a managed-sidecar launch path. CSP and IPC are fixed and local-only.
- The VS Code extension has a status bar (model, availability, earliest ETA), decisions picker, deadline plan panel, pin/switch-mode commands, Studio launch, Start/Stop/Doctor terminal commands, workspace profile detection, and live SSE with polling fallback.
- Agent compatibility snippets for OpenCode, Cline, Continue, and Aider are in `docs/guides/connect-agents.md`, with explicit "not live-tested" caveats for the clients that were not installed.

## Evidence

- `pytest -q`: 213 passed.
- `ruff check .`: all checks passed; `ruff format --check .`: 240 files formatted.
- `mypy src/ops`: success, no issues in 107 source files.
- `cargo fmt --check` on the Tauri crate: clean.
- `node --check` on all four Studio modules: clean; Studio helper tests: 5 passed.
- VS Code extension: TypeScript compile clean; 6 gateway-client tests passed; `.vsix` packaged (`ops-adaptive-model-optimizer-0.1.0.vsix`, about 18 KB).
- Diagnostics bundle checked for size/redaction locally; no provider keys or prompt text are collected.

## Acceptance status

| Requirement | Result |
|---|---|
| `ops start` launches reliably; `ops doctor` flags a broken setup | service and doctor paths tested; live mock start/status/stop recorded |
| Tauri app builds and runs on Ubuntu; tray and notifications work | source, config, capabilities, icons, and sidecar script are present; `cargo check` reached native deps then stopped because this container lacks `glib-2.0.pc`; no tray/notification run |
| VS Code extension installs from `.vsix` and shows live status | `.vsix` builds and client tests pass; not installed into a running VS Code window here |
| Compatibility matrix filled for OpenCode, Cline, Continue, Aider | filled with exact snippets and honest verification status; only OpenCode is installed, and no live client task was run |
| Diagnostics bundle contains no secrets | redaction paths and bundle structure tested; no live provider keys were present to leak |

## Honest limitations

- The Tauri binary was not built in this offline container. Missing Linux native packages are documented in `docs/guides/desktop.md`; a Wayland/GNOME tray run still needs a normal desktop host.
- The VS Code webview and commands were not exercised inside VS Code. Protocol tests use mocked `fetch`; an F5 or `@vscode/test-electron` run is still required for UI claims.
- No Cline, Continue, or Aider installation was available. Their snippets are authored from documented OpenAI-compatible settings, not recorded sessions.
- No live provider, account, key, or paid call was used. Several provider limits remain `UNKNOWN`.
- Desktop screenshots/recordings for the business track were not captured.
- No commit was created because commits require an explicit user request.

## Design decisions

The desktop shell is deliberately thin: it supervises a process, renders status, and opens Studio. Routing, auth, quota, and secrets stay in one place. The extension is similarly a client; even pin/switch-mode actions reuse Studio auth and CSRF instead of inventing a second control plane. This avoids duplicated policy and keeps the "no keys in the editor" promise simple to audit.

## Next

Day 10 covers mobile and cross-platform packaging. Inputs are in `inputs/day10_inputs.md`. The unresolved desktop items are concrete: install Tauri's native prerequisites, build and run on Ubuntu Wayland, then record tray/notification/deep-link evidence before adding Windows/macOS jobs to CI.
