# PART 10 — Day 10: Mobile, Packaging, Cross-Platform

## 0. Snapshot
- **Goal:** "download, extract, run" on Linux, Windows and macOS (best-effort tested) plus an Android remote client.
- **You will have:** installers/archives per OS with checksums, install/uninstall scripts, Android PWA (installable) with optional APK wrapper, secure remote-access guide, release pipeline in CI.
- **Experience:** packaging is slow and fiddly. Test in clean containers/VMs; do not trust your dev machine. Mark platforms honestly: *tested* vs *experimental*.
- **Business track:** the Download page is a conversion point. Prepare its copy, screenshots and system requirements.

## 1. Your inputs (`inputs/day10_inputs.md`)
| Input | Where | How | When |
|---|---|---|---|
| Android device/emulator | your phone or Android Studio AVD | note version | 08:30 |
| Remote access method | you | LAN only, or a tunnel you control (e.g. VPN/SSH/Cloudflare tunnel account you own) | 08:30 |
| Windows/macOS test VMs | team/friends | list + OS versions | 08:30 |
| Version number | team | start `0.1.0` | 09:00 |

## 2. Tasks

### T-10.1 Linux packages
```
Create scripts/package_linux.sh producing: ops-<ver>-linux-x86_64.tar.gz (portable:
bundled Python via uv/pyinstaller or venv), AppImage for the Tauri app, .deb (optional).
install.sh: installs under ~/.ops by default, no sudo unless asked, prints actions,
refuses to overwrite configs, adds `ops` to PATH with consent; uninstall.sh. SHA256SUMS.
Test in a clean Ubuntu container and VM.
```

### T-10.2 Windows and macOS packages (best-effort)
```
Use GitHub Actions matrix builds: Windows (zip + PowerShell install.ps1; optional MSI),
macOS (tar.gz or dmg; note unsigned builds need user approval). Include smoke tests
(`ops --version`, `ops serve --mock` + healthz) in CI. Label each artifact EXPERIMENTAL
until a human has tested it on real hardware/VM.
```

### T-10.3 Android PWA
```
Create mobile/pwa (or reuse Studio as responsive PWA): manifest, service worker (cache static
shell only; never cache API responses with secrets), installable on Android, screens:
Status, Plan, Decisions, Approve-paid prompts, Submit-task (text + deadline), Pause/Resume.
Auth: session token stored securely; HTTPS required for non-local connections.
```

### T-10.4 Optional APK wrapper
```
Wrap the PWA with Capacitor or a Trusted Web Activity to produce an installable .apk
(sideload from GitHub Releases). Store gateway URL + token in Android Keystore. No provider
keys on the phone. Add push-like notifications via the PWA/Notifications API or local polling.
```
Play Store submission is optional and involves a developer fee `[verify]`; skip for v0.1.

### T-10.5 Secure remote access guide
`docs/guides/remote.md`: default LAN-only; require password; recommended private tunnel/VPN you control; never expose the gateway to the open internet without auth + HTTPS + rate limit; how to revoke sessions; how to rotate tokens.

### T-10.6 Release pipeline
```
Create .github/workflows/release.yml: on tag v*, build all artifacts, generate SHA256SUMS,
create GitHub Release with notes from CHANGELOG.md, attach artifacts, run smoke tests,
produce SBOM (cyclonedx) and run pip-audit/npm audit; fail the release on high findings.
```

### T-10.7 Download page data
Generate `web/site/downloads.json` (version, files, checksums, requirements, status: tested/experimental) consumed by the site tomorrow+.

### T-10.8 Minimal-storage audit
`ops doctor --disk`: report size per component (app, db, traces, indexes, models). Implement trace rotation caps and `ops purge --traces --older-than`. Target: app < 200 MB without models.

## 3. Acceptance
- [ ] Clean Ubuntu container: extract → install → `ops serve --mock` → healthz OK
- [ ] Windows and macOS CI smoke tests green (or documented failures)
- [ ] Android PWA installs and shows live status from the laptop gateway
- [ ] Release workflow dry-run produces artifacts + SHA256SUMS + SBOM
- [ ] Disk audit report within targets

## 4. Time budget
Linux 2.5h · Win/mac CI 2h · PWA 1.5h · APK 1h · remote guide/release 1h · disk audit 0.5h · ritual 0.5h.

## 5. Cut rules and risks
- Cut order: APK wrapper → macOS dmg (ship tar.gz) → .deb/AppImage (ship tar.gz).
- Never cut: Linux tar.gz + install script, checksums, honest platform labels.
- Risk: unsigned binaries trigger OS warnings. Explain in docs; code signing is a post-launch task.

## 6. Handoff to Day 11
Fill `inputs/day11_inputs.md`: the models for your evaluation pool (5–8), daily quota budgets to simulate, and your decision on whether to spend a small amount on a reference paid model.
