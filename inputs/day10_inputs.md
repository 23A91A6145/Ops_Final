# Day 10 inputs — mobile, packaging, cross-platform, and release

Generated from `plan/PART_10.md` and the Day 9 handoff. These are defaults, not verified infrastructure. Replace them before publishing any artifact as "tested".

## Targets and labels

| Target | Priority | Current status |
|---|---|---|
| Ubuntu 26.04 x86_64, GNOME/Wayland | required | host available; Tauri native build blocked here by missing `glib-2.0.pc`/WebKitGTK packages |
| Clean Ubuntu container | required | install from `ops-<ver>-linux-x86_64.tar.gz` and smoke-test `ops serve --mock` |
| Windows 11 x86_64 | best-effort | no VM/host confirmed; mark artifacts EXPERIMENTAL |
| macOS 14+ arm64 | best-effort | no machine confirmed; ship tar.gz before dmg; unsigned builds need approval |
| Android PWA | required if a device exists | no Android device or AVD confirmed |
| Optional APK wrapper | cut first | no Android Studio/Keystore setup confirmed |

Version for this cycle: `0.1.0`.

## Local facts

- Host: Linux 7.0.0-44-generic, Ubuntu 26.04, GNOME on Wayland, x86_64.
- Python 3.14.4 local; project target is 3.12.
- Node v24.18.0, npm 11.16.0, cargo/rustc 1.97.1.
- VS Code 1.148.0; OpenCode 1.18.3.
- Built on Day 9: `ops-adaptive-model-optimizer-0.1.0.vsix` (VS Code) and Tauri source with debug/release fallback to `ops` on `PATH`.
- Missing native packages for the Tauri build: `libwebkit2gtk-4.1-dev`, `libgtk-3-dev`, `libayatana-appindicator3-dev`, `librsvg2-dev`, and `glib-2.0` pkg-config metadata. Install these before claiming a desktop build.

## Android

- Device/emulator: UNKNOWN. No serial, AVD, or Android Studio project was confirmed.
- Minimum target if added: Android 10+ with a current Chrome/WebView.
- PWA must be served over HTTPS for a non-loopback phone connection. Loopback-only gateway means the phone needs a private tunnel or reverse proxy that the user controls.
- Cache only the static shell. Never cache API responses, session cookies, CSRF tokens, decisions, uploads, or prompts.
- Session storage choice: PWA uses the existing Studio HttpOnly cookie where same-origin; an APK wrapper must use Android Keystore and never store provider keys.
- Notifications: prefer in-app live status and explicit "limit near" banners first; push is optional.

## Remote access

- Default: LAN only, auth enabled, no public bind.
- Allowed for testing: private VPN, SSH local-forward, or a tunnel the user owns.
- Not allowed without extra work: exposing `0.0.0.0:8787` directly to the public internet.
- Required before remote exposure: strong local password, HTTPS termination, rate limiting at the proxy, session revocation, and an explicit warning that provider keys live on the host.
- Tunnel provider/account: UNKNOWN. No account or domain is configured.

## Packaging constraints

- Linux archive must run without network and without compiling Rust. Prefer a bundled Python runtime or a documented venv bootstrap; do not assume system Python 3.12.
- `ops --version`, `ops serve --mock`, and `/healthz` are the minimum smoke tests in every package job.
- Checksums (`SHA256SUMS`) are mandatory. SBOM and dependency audit failures should block a release on high findings.
- Windows/macOS artifacts stay labelled EXPERIMENTAL until a human runs them on real hardware or a VM.
- Code signing is post-launch for v0.1; document the warnings.

## Test infrastructure

- Clean Ubuntu container: can be created locally with Docker/Podman if available; otherwise use a fresh VM.
- Windows VM: UNKNOWN.
- macOS VM/host: UNKNOWN.
- Android device/emulator: UNKNOWN.
- CI: existing GitHub Actions runs Python checks; packaging matrix and release jobs are not yet added.

## Disk and retention

- Target app size: under 200 MB without models.
- `.ops/` currently holds auth DB, quota DB, explain JSONL, checkpoints, memory, uploads, indexes, reports, and update cache.
- `ops purge` covers logs, cache, reports, auth, and all; `--older-than` and trace rotation are planned for Day 10.
- No model weights are stored by Ops; Ollama models live outside the app.

## Release pipeline defaults

- Trigger: tag `v*`.
- Artifacts: Linux tar.gz + SHA256SUMS; Windows/macOS best-effort archives; optional PWA bundle.
- Notes: derive from `CHANGELOG.md`.
- Checks: pytest, ruff, mypy, Studio node tests, extension tests, package smoke tests.
- Audit: pip-audit and npm audit; fail on high findings until a documented exception exists.
- No automatic publishing to package registries or app stores in v0.1.
