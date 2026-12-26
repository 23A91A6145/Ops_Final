# VS Code extension guide

The extension lives in `extensions/vscode/` and talks only to the local gateway.

## Install

```bash
cd extensions/vscode
npm install
npm test
npm run package
code --install-extension ops-adaptive-model-optimizer-0.1.0.vsix
```

The extension targets VS Code `^1.90.0`; this host runs `1.148.0`.

## Use

Start the gateway first (`Ops: Start gateway` or `ops start`). The status bar shows the selected/pinned model, available quota rows, and the earliest forecast exhaustion ETA. Estimates are labelled in the panel.

| Command | Behaviour |
|---|---|
| `Ops: Refresh status` | Re-read status, decisions, and forecast. |
| `Ops: Show status` | Modal summary of gateway, mode, quota, profile, and sign-in state. |
| `Ops: Show decisions` | Quick pick of recent routing decisions; no prompt text is stored. |
| `Ops: Plan task with deadline` | Asks for task, deadline, and type; renders the plan table, risks, and options in the side panel. |
| `Ops: Pin model` | Pins or unpins a model for the `studio-live` session. Requires local sign-in. |
| `Ops: Switch mode` | `free_only`, `ask_before_paid`, or `paid_allowed`; paid modes ask for confirmation. |
| `Ops: Open Studio` | Opens the local `/app/` dashboard in the browser. |
| `Ops: Start gateway` / `Stop gateway` / `Run doctor` | Sends a fixed command to an `Ops` terminal. |
| `Ops: Sign in / out` | Local Studio account only; stores the session and CSRF token in SecretStorage. |

Keyboard defaults: `Ctrl+Alt+O` open Studio, `Ctrl+Alt+P` plan task, `Ctrl+Alt+M` pin model.

## Live versus polling

The panel shows `live` when `/v1/ops/events` connects and `polling` when it falls back to `ops.refreshIntervalSeconds`. Live events require a local sign-in; public status, decisions, and forecast reads do not. The status bar flips to `Ops offline` with a Start/Doctor action when the gateway is unreachable.

## Settings

| Setting | Default |
|---|---|
| `ops.gatewayUrl` | `http://127.0.0.1:8787` |
| `ops.refreshIntervalSeconds` | `8` |
| `ops.cliPath` | `ops` |

Only loopback `http://` URLs are accepted. There is no remote mode.

## Privacy and limits

- The extension never stores provider API keys, prompts, or response bodies.
- The local session token and CSRF token are stored in VS Code SecretStorage; the password is never stored.
- Workspace profile detection only checks for project manifest files. File contents are not uploaded.
- Quota and ETA values are estimates from the gateway; they are not guarantees.

## Verification status

- TypeScript compile: clean.
- `node --test test/*.test.js`: 6 tests pass with mocked `fetch`.
- `.vsix`: built locally as `ops-adaptive-model-optimizer-0.1.0.vsix`.
- The webview and commands were not exercised inside a running VS Code window in this offline session. Use `F5` from `extensions/vscode/` and record the host/version before marking a UI run verified.
