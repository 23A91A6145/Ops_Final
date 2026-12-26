# Desktop shell guide

The Tauri desktop app wraps the same local gateway as the CLI. It does not duplicate routing, auth, or provider storage.

## What is implemented

- Managed gateway: Start/Stop, health polling, log file under the app log directory, graceful stop on quit.
- Main window: gateway state, version, mode, uptime, quota rows, recent decisions, Start/Stop/Open Studio, and a start-at-login switch.
- Tray menu: Status, Pause, Resume, Open Dashboard, Switch mode, Quit.
- Notifications: model switch and blocked/near-limit state, polled every 20 seconds.
- Deep links: `ops://studio`, `ops://settings`; other links focus the main window.
- Single instance: a second launch focuses the existing window and forwards deep links.
- Security: self-only CSP, fixed IPC command list, loopback gateway, no keys in the shell.

The Studio itself opens as a separate webview window at `/app/`. Mutations there still use the local Studio account and CSRF token.

## Prerequisites (Ubuntu)

```bash
sudo apt install build-essential curl wget file libssl-dev \
  libwebkit2gtk-4.1-dev libgtk-3-dev libayatana-appindicator3-dev librsvg2-dev
```

For tray icons on GNOME, install/enable an AppIndicator extension. Wayland is supported by the webview, but tray visibility and global shortcuts depend on the desktop shell.

## Run from source

```bash
cd desktop
npm install
npm run dev
```

Development uses `ops` from `PATH` or `OPS_BIN`:

```bash
export OPS_BIN=/home/cherry/Ops/ops/.venv/bin/ops
npm run dev
```

Optional environment:

| Variable | Meaning |
|---|---|
| `OPS_BIN` | Gateway executable or CLI to launch. |
| `OPS_GATEWAY_URL` | Gateway base URL, default `http://127.0.0.1:8787`. |
| `OPS_DESKTOP_CONFIG` | Config path passed to `ops serve --config`. |

## Sidecar and packaging

```bash
cd desktop
python -m pip install pyinstaller
npm run sidecar
```

The script writes `src-tauri/binaries/ops-<target-triple>`, bundles the Studio and Data Hub
resources into the sidecar, and prints the `externalBin` line to add under `bundle` in
`src-tauri/tauri.conf.json`. Then:

```bash
npm run build
```

If the sidecar is absent, the app falls back to `OPS_BIN` and then `ops` on `PATH`.

## Local build status

`cargo check` reached native dependencies but stopped at `glib-sys` because this container does not have `glib-2.0.pc`. Install the prerequisites above on a normal Ubuntu host, then run:

```bash
cd desktop/src-tauri
cargo check
cargo build
```

The Tauri source was formatted with `cargo fmt`; a full native build and a Wayland tray/notification run were not completed in this offline session. Record the host, GPU/compositor, notification server, and tray extension before claiming desktop verification.

## Troubleshooting

| Symptom | Check |
|---|---|
| Window opens, gateway stays offline | Start the gateway manually and inspect the app log; set `OPS_BIN`. |
| Tray icon missing on GNOME | AppIndicator extension and `libayatana-appindicator3`. |
| No notifications | Desktop notification daemon and Do Not Disturb. |
| Deep link opens a second instance | Single-instance plugin registration; launch through the installed bundle, not a raw binary. |
| Studio blank | Gateway healthy, Studio enabled, `/app/` reachable in a browser. |
