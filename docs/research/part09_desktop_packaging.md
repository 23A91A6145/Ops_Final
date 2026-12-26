# PART_09 research — desktop packaging on Linux and Tauri 2

## Sources reviewed

- Tauri 2 system tray: https://v2.tauri.app/learn/system-tray/
- Tauri 2 deep linking: https://v2.tauri.app/plugin/deep-linking/
- Tauri 2 autostart: https://v2.tauri.app/plugin/autostart/
- Tauri 2 single instance: https://v2.tauri.app/plugin/single-instance/
- Tauri 2 sidecar/embedded binaries: https://v2.tauri.app/develop/sidecar/
- Tauri 2 Linux prerequisites: https://v2.tauri.app/start/prerequisites/

## What the shell needs

A desktop shell for Ops is thin by design: it must start and stop the local gateway, show readiness and quota, open Studio, and surface limit/switch notifications. Routing, storage, auth, and provider keys stay in the Python gateway. This keeps the desktop app out of the keyring and avoids duplicating policy.

Tauri 2 is the chosen shell over Electron because the UI is local HTML and the Rust process overhead is small. The frontend is plain HTML/CSS/JS with `withGlobalTauri` enabled, so there is no Node build step for the window.

## Tray and window lifecycle

- The tray feature is opt-in via the `tray-icon` Cargo feature.
- `TrayIconBuilder` owns the menu and click handler. Left click shows the main window; the menu carries Status, Pause, Resume, Dashboard, Mode, and Quit.
- Closing the window hides it instead of exiting, so the tray remains the control surface. Quit stops the managed sidecar first.
- GNOME on Wayland requires an AppIndicator extension and the `libayatana-appindicator3` runtime for tray icons to appear. This is an environment dependency, not an Ops bug.
- Notifications go through the Tauri notification plugin; the desktop notifier thread polls the local gateway instead of asking the gateway to push to the OS.

## Deep links and single instance

The `ops://` scheme is registered through the deep-link plugin. A second launch must not create a second gateway, so the single-instance plugin is registered first and its `deep-link` feature forwards URLs into the running instance. On Linux and Windows the app registers schemes at runtime; macOS needs bundle metadata. Deep links only route within the app: `ops://studio` opens Studio, `ops://settings` opens settings, and any other link focuses the main window.

## Autostart

The autostart plugin maps to XDG autostart on Linux, a LaunchAgent on macOS, and the registry on Windows. The UI exposes one switch for "Start at login"; the actual gateway health is still shown separately, because autostart only starts the shell.

## Sidecar packaging

The gateway binary is a PyInstaller one-file build named `ops` and placed under `src-tauri/binaries/ops-<target-triple>` for Tauri's `externalBin` bundling. At runtime the shell prefers `OPS_BIN`, then bundled resources, then `ops` on `PATH`. A development build can therefore use the editable Python CLI without a sidecar. `desktop/scripts/build-sidecar.py` produces the sidecar and prints the `externalBin` config line; it is intentionally not run automatically because PyInstaller and signing are release concerns.

## Host result

`cargo check` in this Ubuntu container stopped at `glib-sys` because `glib-2.0.pc` is absent. The compile reached native dependencies, so the Rust source and crate resolution were exercised, but a full desktop binary was not produced here. A normal Ubuntu build needs:

```bash
sudo apt install build-essential curl wget file libssl-dev \
  libwebkit2gtk-4.1-dev libgtk-3-dev libayatana-appindicator3-dev librsvg2-dev
```

## Security decisions

- CSP is self-only plus Tauri IPC; no remote content is loaded in the main window.
- IPC commands are a fixed list: gateway status/snapshot/start/stop, open Studio, and autostart read/write.
- The shell never sees provider API keys. Studio auth remains in the Python process.
- The gateway binds loopback by default; the shell does not add a remote mode.
