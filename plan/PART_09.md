# PART 09 — Day 9: Desktop App, CLI Polish, VS Code Extension

## 0. Snapshot
- **Goal:** Ops feels like an installable product on desktops and inside the editor, not only a local web page.
- **You will have:** Tauri desktop shell with tray, auto-start gateway, deep links; polished `ops` CLI with help, completion and diagnostics; VS Code extension (status bar, commands, plan panel); update-check mechanism.
- **Experience:** packaging and OS quirks. Expect Wayland/GNOME specifics on your Ubuntu machine; test there first, then use VMs/CI for Windows/macOS.
- **Business track:** this is the "looks like a company" day. Record screen captures for the website: desktop tray, VS Code panel, CLI.

## 1. Your inputs (`inputs/day09_inputs.md`)
| Input | Where | How | When |
|---|---|---|---|
| Desktop targets | team | Linux required; Windows/macOS best-effort | 08:30 |
| Test machines/VMs | team | list available VMs or friends' laptops | 08:30 |
| VS Code version(s) | your editor | `code --version` | 08:30 |
| Tray menu items | you | e.g. Status, Pause, Open Studio, Quit | 09:00 |

## 2. Tasks

### T-9.1 Gateway as a managed service
```
Implement ops/service.py: start/stop/status of the gateway as a subprocess with a pid file,
log rotation, port conflict handling, health checks and graceful shutdown. CLI:
`ops start|stop|status|logs|doctor`. `ops doctor` checks Python, Ollama, keyring, ports, disk
usage, provider connectivity, clock skew, stale limits.
```

### T-9.2 CLI polish
```
Polish src/ops/cli/main.py using Typer: consistent subcommands (init, serve, keys, models,
quota, plan, task, explain, forecast, report, hub, eval, doctor, purge, version), rich help
with examples, shell completion install command, JSON output flag, exit codes, helpful
errors. Snapshot tests for help text.
```

### T-9.3 Tauri desktop shell
```
Create desktop/ (Tauri). Features: bundle/launch gateway sidecar, open the Studio UI in a
webview, system tray (Status, Pause/Resume, Open Dashboard, Switch mode, Quit),
notifications for 'limit near', 'switched', 'deadline at risk', single-instance lock,
start-on-login option, first-run onboarding hook. Security: CSP, no remote content,
allow-list IPC commands only. Build on Ubuntu; keep Windows/macOS configs in repo.
```

### T-9.4 VS Code extension
```
Create extensions/vscode (TypeScript): status bar item (model + quota + ETA), commands
'Ops: Show decisions', 'Ops: Plan task with deadline', 'Ops: Pin model', 'Ops: Switch mode',
a side panel webview with the plan table and live events, settings for gateway URL,
workspace-level project profile detection, 'Ops: Open Studio'. No keys stored in the
extension. Package as .vsix with vsce; test with @vscode/test-electron.
```

### T-9.5 Editor-agent compatibility pack
`docs/guides/connect-agents.md`: exact config for OpenCode (provider block), Cline, Continue, Aider (OpenAI-compatible base URL). Test each with `ops/auto` and record caveats (tools support, streaming differences). Provide copy-paste snippets and a compatibility matrix.

### T-9.6 Update check and version info
Implement `ops update --check` that queries GitHub Releases (unauthenticated, rate-limited) and prints release notes; never auto-downloads silently. Add `ops version --json` with commit hash and build date.

### T-9.7 Crash and diagnostics bundle
`ops doctor --bundle` creates a redacted zip of logs, config (secrets removed), versions, and recent decisions for support. Add a preview step so users can inspect before sharing.

## 3. Acceptance
- [ ] `ops start` launches the gateway reliably; `ops doctor` flags a deliberately broken setup
- [ ] Tauri app builds and runs on Ubuntu; tray and notifications work
- [ ] VS Code extension installs from .vsix and shows live status
- [ ] Compatibility matrix filled for OpenCode, Cline, Continue, Aider
- [ ] Diagnostics bundle contains no secrets (grep test)

## 4. Time budget
Service/CLI 2h · Tauri 2.5h · VS Code ext 2.5h · compatibility 1h · update/bundle 0.5h · ritual 0.5h.

## 5. Cut rules and risks
- Cut order: update check → Tauri notifications → extension side panel (keep status bar + commands).
- Never cut: `ops doctor`, service management, agent compatibility docs.
- Risk: Tauri/Rust build time on CPU laptop. Prebuild in CI; consider Electron-free fallback: launch Studio in default browser from a tray helper.

## 6. Handoff to Day 10
Fill `inputs/day10_inputs.md`: Android test device or emulator, whether you can use a VPS/tunnel you control, Windows/macOS VM access.
