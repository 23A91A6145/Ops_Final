# Day 10 conclusion — packaging, PWA, and honest cross-platform labels

Ops can now be packaged, installed without sudo, served as an installable PWA, and released through a tag-driven GitHub Actions workflow. The Linux source install path was exercised end to end in this session; Windows/macOS artifacts and the Android device run remain CI/hardware-dependent and are labelled accordingly.

## What works

- **Frozen-app paths.** `ops/paths.py` resolves resources from PyInstaller's `sys._MEIPASS`, from `OPS_RESOURCE_ROOT` for venv installs, or from the repo root. The gateway Studio directory, Data Hub schema/fixtures/seed, and version/git root now use it. `GatewayService` launches the bundled binary correctly when frozen.
- **Linux packages.** `scripts/package_linux.sh` builds `ops-<version>-linux-<arch>.tar.gz` with a PyInstaller onedir when available and a source layout otherwise. The archive carries `install.sh`, `uninstall.sh`, `README.txt`, `VERSION`, and is recorded in `dist/SHA256SUMS`.
- **Install/uninstall.** `install.sh` defaults to `~/.ops`, never uses sudo, refuses to touch existing configuration, installs bundled resources for venv builds, and only edits PATH with `--add-path`. `uninstall.sh` keeps data unless `--purge-data` is passed.
- **Windows/macOS scripts.** `scripts/package_windows.ps1`, `install.ps1`, `uninstall.ps1`, and `scripts/package_macos.sh` mirror the Linux flow. macOS archives document the unsigned/Gatekeeper warning.
- **Release pipeline.** `.github/workflows/release.yml` builds Linux/macOS/Windows artifacts, smoke-tests each artifact (`--version`, `start --mock`, `/healthz`, `stop`), generates a CycloneDX SBOM and `SHA256SUMS`, runs `pip-audit`/`npm audit`, and publishes a GitHub Release on `v*` tags. CI also gained a source-package install job.
- **Android PWA.** Studio now ships `manifest.webmanifest`, 192/512 icons, and a service worker that caches only the static `/app/` shell. `/v1/*`, `/healthz`, and docs are never cached. The manifest is served as `application/manifest+json`; CSP allows `worker-src`/`manifest-src` self only.
- **Secure remote access.** Non-loopback binding now fails fast without `server.password`; with a password, every route except `/healthz` requires HTTP Basic auth, with 10 failed attempts per client per minute returning 429. `docs/guides/remote.md` covers tunnel/VPN options, HTTPS for the PWA, session revocation, and key rotation.
- **Disk audit and retention.** `ops doctor --disk` reports app/database/traces/indexes/models with an app target of 200 MB. Explain and collector logs rotate at 5 MiB with 3 backups. `ops purge --traces --older-than DAYS` filters by mtime and requires `--traces`.
- **Download metadata.** `scripts/update_downloads.py` writes `web/site/downloads.json` with version, artifact URLs, SHA-256, requirements, and tested/experimental status.

## Evidence

- `pytest`: **229 passed** (15 new PART_10 tests plus one resource-override test).
- `ruff check .`: all checks passed; `ruff format --check .`: **249 files** formatted.
- `mypy src/ops`: success, no issues in **110** source files.
- Studio `node --check` (including the service worker) clean; Studio helper tests pass (5).
- Linux source package built: `dist/ops-0.1.0.dev1-linux-x86_64.tar.gz`; `sha256sum -c SHA256SUMS` passes.
- Source install into a temporary prefix succeeded (`pip` built the wheel and installed dependencies); `ops --version` returned `0.1.0.dev1`.
- Live source-install smoke: `ops start --mock --port 18896` → `/healthz` 200 → `/app/` 200 → `/app/service-worker.js` 200 → `/app/manifest.webmanifest` 200 (`application/manifest+json`) → `/v1/ops/status` 200 → `ops stop`.
- Remote gate smoke with `0.0.0.0` + password: `/healthz` 200, `/v1/ops/status` 401 without auth, 200 with Basic auth, `/app/` 401 without auth. Without a password, `ops serve --host 0.0.0.0` exits with the documented message.
- Disk audit on the installed copy: app `1.8 MiB`, database `100 KiB`, indexes `56 KiB`, traces `899 B`, models `0 B`; app within the 200 MB target.

## Acceptance status

| Requirement | Result |
|---|---|
| Clean Ubuntu: extract → install → `ops serve --mock` → healthz | Verified with a source archive in a temporary prefix on this Ubuntu host; a separate clean container/VM run was not available |
| Windows and macOS CI smoke tests green (or documented) | Workflows and scripts are written; not executed here (no Windows/macOS runner or PyInstaller install in this session) |
| Android PWA installs and shows live status from the laptop gateway | Manifest, icons, service worker, and mobile Studio routes are present; no Android device/AVD was available for an install test |
| Release workflow dry-run produces artifacts + SHA256SUMS + SBOM | Workflow is defined and YAML-valid; it has not run on GitHub Actions yet |
| Disk audit report within targets | Verified locally; app well under 200 MB without models |

## Honest limitations

- PyInstaller was not installed in this offline session, so only the **source** Linux archive was built. The release workflow exercises the PyInstaller path on CI runners.
- The "clean Ubuntu" check used a fresh temporary prefix on the same host, not a fresh container or VM.
- Windows and macOS archives, PowerShell installers, and the CI matrix were authored but not executed here. Both remain **EXPERIMENTAL** until a human runs them.
- No Android device, emulator, or tunnel account was available. The PWA could not be installed or exercised on a phone. The optional APK/Capacitor/TWA wrapper was cut per the plan's cut order.
- The Tauri desktop binary still cannot be built in this container (missing `glib-2.0.pc`/WebKitGTK); packaging here is CLI + Studio, not the native desktop bundle.
- Code signing for Windows/macOS and Play Store submission are explicitly post-launch.
- No commit was created because commits require an explicit user request.

## Design decisions

Resources are resolved through one function with three sources: `_MEIPASS` for frozen builds, `OPS_RESOURCE_ROOT` for venv installs, and the repo root for development. That keeps the packaging change small and avoids duplicating files into the Python package. Remote access stays opt-in: loopback is the default, non-loopback needs a password, and Basic auth plus a per-client failure limiter protect the gateway before a user adds a tunnel. The PWA caches only the shell so session cookies, CSRF tokens, decisions, and uploads never land in the browser cache.

## Next

Day 11 is evaluation, analytics, and hardening. Inputs are in `inputs/day11_inputs.md`: choose 5–8 models for the evaluation pool, define simulated daily quota budgets, and decide whether to spend on a reference paid model. The packaging items still needing a human are a clean-container run, real Windows/macOS smoke tests, and an Android install over HTTPS.
