# Remote access

Ops is a local control plane. Keep it on loopback unless you have a specific
reason to reach it from another device, and then put it behind a private tunnel
you control.

## Default: loopback only

The gateway binds to `127.0.0.1:8787` by default. Agents on the same machine use
`http://127.0.0.1:8787/v1`. Studio, the desktop shell, and the VS Code extension
are designed for this mode.

## Before you bind beyond loopback

1. Set a server password in `ops.yaml` (never commit it):

   ```yaml
   server:
     host: 0.0.0.0        # or a private interface address
     port: 8787
     password: "choose-a-long-random-value"
     allowed_hosts: ["ops.example.internal"]
   ```

   Add every DNS name a browser or proxy will use in the `Host` header. Loopback names and
   `server.host` are accepted automatically; unknown `Host` values are rejected. Requests with a
   cross-origin `Origin` header are also rejected unless they are same-origin.

2. Start the gateway:

   ```bash
   ops serve --config ops.yaml
   ```

   Ops refuses to bind to a non-loopback address when `server.password` is
   empty. When it is set, every request except `/healthz` must use HTTP Basic
   auth (`curl -u :PASSWORD ...`, or the browser's password prompt), even if the
   bind address is loopback. Ten failed attempts per client within a minute
   return HTTP 429. Requests carrying proxy headers such as `X-Forwarded-For`
   are treated as remote and also require the password.

3. Prefer a private tunnel over a public socket. Options you control include:

   - WireGuard/Tailscale on your own devices (recommended: no public listener).
   - An SSH port-forward you own: `ssh -L 8787:127.0.0.1:8787 host`.
   - A Cloudflare Tunnel or reverse proxy you administer, with its own access
     policy in front of Ops.

   Never expose port 8787 directly to the open internet, even with a password.
   A public listener needs TLS termination, authentication at the proxy, rate
   limiting, and monitoring.

## HTTPS is required for the Android PWA

Browsers only allow service workers and "Add to Home screen" in a secure
context. `http://localhost` and `http://127.0.0.1` count as secure; a phone
connecting over the LAN does not. Use an HTTPS tunnel or a reverse proxy with a
trusted certificate. Session cookies are always marked `Secure` when `server.host`
is non-loopback; if Ops stays loopback-only behind TLS, set `auth.secure_cookies: true` explicitly.

## Rotating and revoking

- Studio sessions: sign out in the UI, or reset the account password, which
  revokes existing sessions:

  ```bash
  ops auth reset --email admin@localhost
  ```

- Remote Basic password: edit `server.password` and restart the gateway with
  `ops stop && ops start --config ops.yaml`.

- Provider keys: re-run `ops keys set <provider>` to replace a key in the OS
  keyring. Keys are never stored on the phone; the PWA only talks to your
  gateway.

## Phone checklist

- Install the PWA from the browser menu ("Install app" / "Add to Home screen")
  while connected over HTTPS.
- Keep provider keys on the laptop/desktop, not on the phone.
- Revoke access by removing the device from your tunnel/VPN and resetting the
  server password.
- Treat any LAN as untrusted. A café or hotel Wi-Fi network should use a tunnel,
  never a direct bind.
