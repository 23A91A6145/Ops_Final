# Production readiness (single-node)

This guide covers the supported production shape for the current codebase: **one self-hosted
Linux host**, local accounts, loopback gateway, and a trusted operator. It is not a multi-tenant
SaaS design. See `docs/LIMITATIONS.md` for what is intentionally unproven.

## Readiness by surface

| Surface | Current posture | Required validation |
|---|---|---|
| CLI + gateway | Beta; core path is tested offline | `pytest`, `ruff`, `mypy`, `preflight`, live `/healthz` |
| Studio | Beta; local auth, CSRF, SSE, workspace writes | Studio acceptance checklist in `docs/guides/studio.md` |
| Desktop (Tauri) | Source/best-effort; native packages not built here | Build on the target OS with its WebKit/GTK toolchain |
| VS Code extension | Source/best-effort; loopback gateway only | `npm test`, `npm run package`, install the `.vsix` |
| PWA / Android | Installable Studio shell; no native Android package | Install over HTTPS in Chrome on Android |

Do not publish a release claim for a surface until the corresponding validation has been run on
the target machine.

## 1. Host and filesystem layout

Use a dedicated unprivileged account and a predictable directory:

```text
/opt/ops/                 application source + .venv
/opt/ops/ops.yaml         local config (not committed)
/opt/ops/limits.yaml      local quota data (not committed)
/opt/ops/provider_training.yaml
/opt/ops/.ops/            runtime state: SQLite, checkpoints, auth, encrypted keys
/opt/ops/workspace/       project roots the gateway may read/write
```

Point `tasks.workspace_root` at `/opt/ops/workspace` when using the hardened systemd example.
Keep provider keys in the OS keyring or encrypted fallback, never in `ops.yaml`.

## 2. Baseline verification

```bash
cd /opt/ops
. .venv/bin/activate
python scripts/preflight.py
pytest -o addopts="" -q
ruff check . && ruff format --check .
mypy src/ops
python scripts/build_docs_site.py
node --test web/studio/tests/*.test.js
```

Preflight warnings about missing config files or provider keys are expected on a mock-only host.
They are not a substitute for configuring the providers you actually plan to use.

## 3. Service installation

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now ops
sudo systemctl status ops
curl -sS http://127.0.0.1:8787/healthz
```

The example service uses `ProtectSystem=strict`, `ProtectHome=true`, syscall filtering, and a
private device namespace. If you keep workspaces outside `/opt/ops/workspace`, add them to
`ReadWritePaths` or the service will be unable to write there.

For secrets in a headless service, use the encrypted keystore fallback:

```bash
sudo install -m 0600 /dev/null /etc/ops/ops.env
sudoedit /etc/ops/ops.env   # OPS_KEYSTORE_PASSWORD=...
```

Then uncomment `EnvironmentFile=-/etc/ops/ops.env` in the unit. Do not pass secrets on the
`ExecStart` command line.

## 4. Gateway security checks

- Bind to `127.0.0.1` unless you have a reviewed remote-access plan.
- Non-loopback binds require `server.password`; put TLS and additional authentication in front. A configured password is enforced even on loopback and for proxied requests.
- `Host` and `Origin` are validated. Loopback names and `server.host` are accepted automatically;
  add a reverse-proxy DNS name to `server.allowed_hosts`.
- After the first local account exists, sensitive `/v1/ops/*` routes require a session; mutating
  routes also require `x-ops-csrf`. Read-only status, decisions, plan, forecast, gate, and private
  policy endpoints remain available for local agent clients.
- Non-loopback binds always mark session cookies `Secure`. On loopback behind an HTTPS proxy, set `auth.secure_cookies: true` when every browser reaches Ops over HTTPS.
- Requests with an unexpected `Host` or a cross-origin `Origin` are rejected. `/healthz` and
  `/health` are exempt so a supervisor can probe the process.

## 5. Reverse proxy and TLS

Terminate TLS at a proxy you control (Caddy, nginx, or a private tunnel). Preserve the original
`Host` header and add that hostname to `server.allowed_hosts`. Never expose port 8787 directly to
the open internet. The password gate is a last line of defence, not a replacement for proxy
authentication, rate limiting, and TLS.

Set `auth.secure_cookies: true` after HTTPS-only access is confirmed for a loopback-bound gateway; non-loopback binds already force secure cookies. Keep `SameSite=Lax` unless a
documented cross-site workflow requires otherwise.

## 6. Backup and restore

Stop the service for a consistent backup, then archive config and state:

```bash
sudo systemctl stop ops
sudo umask 077
sudo tar -czf /var/backups/ops-$(date +%Y%m%d-%H%M%S).tar.gz \
  -C /opt/ops ops.yaml limits.yaml provider_training.yaml .ops
sudo systemctl start ops
```

For SQLite-only database backups, Ops can copy the configured/overridden database and verify the
backup before reporting success:

```bash
ops db backup --config /opt/ops/ops.yaml
ops db integrity-check --config /opt/ops/ops.yaml
```

Restore a verified SQLite backup only with an explicit confirmation flag. The command refuses
non-SQLite targets, checks backup integrity first, saves a safety copy of the current DB, and
restores WAL/SHM sidecars when present:

```bash
sudo systemctl stop ops
ops db restore /var/backups/ops.db.bak-YYYYMMDDTHHMMSSZ --config /opt/ops/ops.yaml --yes
sudo systemctl start ops
curl -sS http://127.0.0.1:8787/healthz
```

Restore into a stopped service on the same or a replacement host:

```bash
sudo systemctl stop ops
sudo tar -xzf /var/backups/ops-YYYYmmdd-HHMMSS.tar.gz -C /opt/ops --no-same-owner
sudo chown -R ops:ops /opt/ops/.ops
sudo systemctl start ops
curl -sS http://127.0.0.1:8787/healthz
ops auth status
```

Back up before upgrades. Test a restore into a spare directory before relying on the archive.
The archive may contain encrypted provider keys, local account hashes, tasks, and workspace
memory; protect it accordingly. Never commit it.

## 7. Upgrade and rollback

1. Take a backup and record the current version (`ops version`).
2. Install the new source or archive into a staging directory.
3. Run preflight and the offline test suite.
4. Stop the service, switch the installed directory or virtualenv, start the service, and check
   `/healthz` plus Studio sign-in.
5. If health or authentication fails, stop the service, restore the previous directory and the
   matching backup, then start it again.

SQLite schemas are local and versioned by code paths; do not downgrade an existing `.ops` directory
without a tested backup.

## 8. Monitoring and logs

- Poll `/healthz` from the supervisor or an external monitor.
- Use `ops logs --lines 200` or `journalctl -u ops` for the service.
- Rotate logs through the service settings (`service.log_max_bytes`, `service.log_backups`) and
  keep systemd/journald limits sane.
- Watch auth failures and unexpected `origin_not_allowed` responses; both indicate either a proxy
  misconfiguration or a hostile browser origin.
- Alerts should cover health failure, repeated 401/429 responses, disk space, and backup age.

## 9. Incident basics

- **Gateway will not start:** check `ops doctor`, the port, and the config parse error in the log.
- **Sign-in broken after a proxy change:** confirm the proxy preserves `Host`, add the hostname to
  `server.allowed_hosts`, and verify the cookie `Secure` flag matches HTTPS.
- **Keys suspected leaked:** revoke at the provider, replace with `ops keys set`, rotate
  `OPS_KEYSTORE_PASSWORD` if used, and inspect logs without copying key values.
- **Unexpected spend:** keep `free_only`/`local_only` on, review `ops gate status`, and narrow the
  daily cap before enabling paid consent.

## 10. Final checklist

- [ ] Dedicated `ops` account and directory permissions reviewed
- [ ] `preflight`, tests, lint, types, docs build, and Studio tests pass
- [ ] Real providers (if any) configured with keys outside the repository
- [ ] `ops.yaml` and `limits.yaml` backed up and not committed
- [ ] Systemd hardening adjusted for the real workspace path
- [ ] Remote access (if any) uses TLS, proxy authentication, and `allowed_hosts`
- [ ] First account created; sensitive routes reject anonymous access
- [ ] Backup and restore rehearsed
- [ ] Desktop/VS Code/PWA surfaces validated on their target devices before claiming support
