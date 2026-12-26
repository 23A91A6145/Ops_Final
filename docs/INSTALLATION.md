# OPS Installation Guide (Local Beta)

- **Version:** `0.1.0.dev1` (Python) / `0.1.0` (Node workspaces & VS Code extension)
- **Verified host OS:** Linux (`ubuntu-class`, x86_64)
- **Status:** Local beta verified with mock providers. Not certified for public production.

## Prerequisites

- **Python:** 3.12–3.14 with `venv` and `pip`
- **Node.js:** >= 20.19 and `npm` (required for building the React `/next/` frontend)
- **bubblewrap (`bwrap`):** Required for default-on sandboxed verification and terminal commands (`sandbox_required: true`, `allow_network: false`). If unprivileged user namespaces are unavailable, `Verifier.run` fails closed (`sandbox_status="unavailable"`).
- **Optional:** Google Chrome/Chromium for browser smoke/a11y checks.

## Option A — Monorepo checkout (recommended for full React `/next/` + API)

```bash
bash scripts/setup.sh
```

This creates `.venv`, installs the package in editable mode (`pip install -e ".[dev]"`), installs npm workspaces, and seeds missing local config files (`ops.yaml`, `limits.yaml`, `provider_training.yaml`) from the committed `*.example` templates without overwriting existing files.

### Launch in offline mock mode (no API keys required)

```bash
# Recommended one-command launcher (builds React app, starts managed mock gateway)
npm run open

# Or foreground gateway only
.venv/bin/ops serve --mock

# Or managed background service
.venv/bin/ops start --mock
.venv/bin/ops status
.venv/bin/ops logs --lines 50
.venv/bin/ops stop
```

- **React app:** `http://127.0.0.1:8787/next/`
- **Classic Studio:** `http://127.0.0.1:8787/app/`
- **Health probe:** `npm run health` or `curl -fsS http://127.0.0.1:8787/healthz`

## Option B — Linux source archive (`dist/ops-0.1.0.dev1-linux-x86_64.tar.gz`)

The source archive includes the Python backend, CLI, classic Studio (`web/studio`), scripts, `data_hub`, and docs. (It does **not** include the React `apps/web` source workspace; use Option A for `/next/`.)

```bash
cd dist
sha256sum -c SHA256SUMS
tar -xzf ops-0.1.0.dev1-linux-x86_64.tar.gz
cd ops-0.1.0.dev1-linux-x86_64
./install.sh --prefix "$HOME/.local/ops" --no-path
"$HOME/.local/ops/bin/ops" --version
"$HOME/.local/ops/bin/ops" doctor --disk
"$HOME/.local/ops/bin/ops" start --mock
```

## Initial owner setup

1. Open `http://127.0.0.1:8787/next/onboarding` (or `/app/#/onboarding`).
2. Create the local owner account (password ≥ 10 characters).
3. All mutations require the session cookie + CSRF header.

## Configuring live providers (optional — never commit secrets)

```bash
cp ops.yaml.example ops.yaml   # edit providers.<name> if needed
.venv/bin/ops keys set groq --from-env GROQ_API_KEY
.venv/bin/ops keys list        # prints presence only, never values
.venv/bin/ops models refresh
.venv/bin/ops serve --config ops.yaml
```

Keys are stored in the OS keyring or encrypted fallback (`.ops/keys/keystore.enc`, mode `0600`, unlocked by `OPS_KEYSTORE_PASSWORD`), never in SQLite or repository files.

## Mock mode vs. live-provider mode

| Aspect | Mock mode (`--mock`) | Live-provider mode |
|---|---|---|
| API keys required | None | Operator-supplied via `ops keys set` / env |
| External calls | Zero | Explicit provider endpoints only |
| Cost | `$0.00` | Governed by `free_only` / paid consent & daily cap |
| Verification status | Fully verified locally | **BLOCKED** until operator supplies keys |
