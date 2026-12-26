# Deployment examples

These examples are for **self-hosted, single-node Ops deployments**. They are not a
multi-tenant SaaS configuration. Ops binds to `127.0.0.1` by default; if you expose it through
a reverse proxy, terminate TLS there. Non-loopback binds always mark cookies `Secure`; for a
loopback-bound gateway set `auth.secure_cookies: true` when the browser always reaches Ops over HTTPS.

## Preconditions

```bash
cd /home/cherry/Ops/ops
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -e ".[dev]"
cp ops.yaml.example ops.yaml
cp limits.yaml.example limits.yaml
cp provider_training.yaml.example provider_training.yaml
python scripts/preflight.py
```

Never commit real `ops.yaml` values, provider keys, or `.ops/` runtime data.

## systemd (Linux)

See `systemd/ops.service.example`. It runs `ops serve --config ops.yaml` under a dedicated
`ops` user from `/opt/ops` with the working directory set to the project root. Adjust `User`,
`WorkingDirectory`, `ExecStart`, and `ReadWritePaths` for your host. The example assumes project
workspaces live under `/opt/ops/workspace`; set `tasks.workspace_root` accordingly or add your
real workspace paths to the unit. For a headless host, install `ops.env.example` as
`/etc/ops/ops.env` with mode `0600` and uncomment `EnvironmentFile` in the unit. The full operator
checklist is in [`docs/guides/production.md`](../docs/guides/production.md).

Install (example):

```bash
sudo install -d -o ops -g ops /opt/ops
sudo rsync -a --exclude .git --exclude .ops --exclude .venv ./ /opt/ops/
sudo python3 -m venv /opt/ops/.venv
sudo /opt/ops/.venv/bin/python -m pip install -e "/opt/ops[dev]"
sudo cp deployment/systemd/ops.service.example /etc/systemd/system/ops.service
sudo systemctl daemon-reload
sudo systemctl enable --now ops
sudo systemctl status ops
curl -sS http://127.0.0.1:8787/healthz
```

Use `ops doctor`, `ops logs`, and the operator runbook for follow-up checks.

## Reverse proxy

For remote browser access, use a TLS-terminating reverse proxy in front of the loopback
gateway. Do not bind Ops to a public interface without a server password and a reviewed threat
model. Keep cookie `Secure` aligned with HTTPS-only access (`auth.secure_cookies: true` for a
loopback bind; non-loopback binds force it) and preserve `SameSite=Lax` unless you have a documented
cross-site workflow.

## Container notes

A container image is not shipped from this repo. If you build one, preserve these invariants:

- Run as a non-root user.
- Mount runtime state (`ops.yaml`, `limits.yaml`, `.ops/`) as persistent volumes.
- Do not bake provider keys into the image.
- Keep the default loopback bind unless you deliberately configure and document exposure.
- Healthcheck against `/healthz`.
