# Day 09 inputs — Desktop, CLI polish, and VS Code extension

Generated from `plan/PART_09.md`, the PART_08 handoff, and the local Linux environment. These are defaults, not user-verified packaging targets. Replace them with real hardware and signing details before shipping installers.

## Desktop targets

| Target | Priority | Notes |
|---|---|---|
| Ubuntu 26.04 x86_64, GNOME on Wayland | required | Detected host: Linux 7.0.0-44-generic, `XDG_CURRENT_DESKTOP=ubuntu:GNOME`, `XDG_SESSION_TYPE=wayland`. |
| Windows 11 x86_64 | best-effort | No local VM confirmed. Tauri config kept in repo; build/signing UNKNOWN. |
| macOS 14+ arm64 | best-effort | No local machine confirmed. Tauri config kept in repo; signing/notarisation UNKNOWN. |

Detected tooling: Python 3.14.4 (target 3.12), Node v24.18.0, cargo/rustc 1.97.1, VS Code 1.148.0 (x64), OpenCode 1.18.3, SQLite 3.46.1.

## Test machines and VMs

- Primary: this Ubuntu GNOME/Wayland host.
- Secondary: UNKNOWN; no Windows or macOS VM confirmed.
- CI: use GitHub Actions for Python checks now; add Tauri build jobs only after the local build succeeds.
- Browser fallback: if Tauri build time blocks the day, launch `/app/` in the default browser from a small tray helper. This is the documented cut path, not the primary target.

## VS Code

- Installed: `1.148.0` (commit `661626d0e72f97806550790a98fb87116c9db825`, x64).
- Extension engine: target `^1.90.0` unless the installed APIs require newer.
- Packaging: `@vscode/vsce` produces `.vsix`; keep the extension dependency-free except for the VS Code API.
- Tests: `@vscode/test-electron` on Ubuntu headless if a virtual display is available; otherwise unit-test command registration and HTTP client logic.
- The extension never stores provider keys; it talks to the local gateway with the same loopback URL.

## Tray menu and shortcuts

| Item | Action |
|---|---|
| Status | Model, mode, quota, and ETA summary. |
| Pause / Resume | Pause or resume the current Studio session (`studio-live` by default). |
| Open Studio | Open `/app/` in the webview or browser. |
| Switch mode | Cycle `free_only` / `ask_before_paid` / `paid_allowed` with confirmation for paid. |
| Doctor | Run the local environment diagnostics. |
| Quit | Stop the sidecar gateway gracefully before exit. |

Keyboard defaults (proposed, not yet implemented):

- `Ctrl+Shift+O`: open Studio.
- `Ctrl+Shift+P` then `Ops:`: command palette group.
- `Ctrl+Alt+P`: plan current task with a deadline.
- `Ctrl+Alt+M`: pin/switch model picker.

## Service and CLI defaults

- PID file: `.ops/ops.pid`.
- Logs: `.ops/logs/gateway.log` with rotation.
- Health probe: `GET /healthz` on the configured host/port.
- Default bind remains `127.0.0.1:8787`.
- `ops doctor` checks Python, Node, Rust/Tauri prerequisites, Ollama, keyring, port availability, disk space, clock skew, stale limits, and provider configuration without making paid calls.
- `ops doctor --bundle` must preview a redacted archive before writing it; never include keys, cookies, prompts, or raw provider responses.

## Compatibility pack inputs

| Agent | Expected transport | Known constraint |
|---|---|---|
| OpenCode | OpenAI-compatible base URL `/v1` | Installed 1.18.3; v2 config shape differs. |
| Cline | OpenAI-compatible base URL `/v1` | Tool/streaming differences UNKNOWN. |
| Continue | OpenAI-compatible base URL `/v1` | Config schema version UNKNOWN. |
| Aider | OpenAI-compatible base URL `/v1` | Tool calling not required; streaming caveats UNKNOWN. |

Use virtual model `ops/auto` or `auto`; test with the mock provider first. Record the exact package versions and any tool/streaming caveats in `docs/guides/connect-agents.md`.

## Offline constraints

- No live provider calls, network fetches, keys, or paid spend in tests.
- Tauri and VS Code packaging may download build dependencies on the developer machine; CI cache them explicitly and keep runtime remote content blocked.
- Screenshots and recordings are business-track outputs; capture only after the local build is stable.

## Research anchors

- `plan/PART_09.md`
- `src/ops/cli/main.py`
- `src/ops/gateway/app.py`
- `web/studio/`
- `docs/guides/gateway.md`
- `docs/guides/studio.md`
- `AGENTS.md` rules 4, 6, 9, 11, and 12
