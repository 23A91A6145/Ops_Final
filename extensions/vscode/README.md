# Ops Adaptive Model Optimizer

Status bar, decisions, and deadline planning for the local Ops gateway.

- Status bar: selected model, quota availability, and the earliest forecast exhaustion ETA.
- `Ops: Plan task with deadline`: p50/p90 ETA, confidence, risks, and options in a side panel.
- `Ops: Show decisions`: recent routing decisions. Prompt text is never stored.
- `Ops: Pin model` and `Ops: Switch mode`: local Studio actions. Paid modes still need the local cap and consent.
- `Ops: Start gateway`, `Ops: Stop gateway`, and `Ops: Run doctor` send fixed commands to an `Ops` terminal.
- `Ops: Open Studio`: opens the local dashboard in your browser.

## Requirements

- A local Ops gateway on `http://127.0.0.1:8787` (configurable). Remote gateway URLs are rejected.
- For pin and mode changes, a local Studio account. Sign in with `Ops: Sign in`.

The extension never stores provider API keys or prompts. It stores only the local session token and CSRF token in VS Code SecretStorage.

## Settings

| Setting | Default | Meaning |
|---|---|---|
| `ops.gatewayUrl` | `http://127.0.0.1:8787` | Loopback gateway URL. |
| `ops.refreshIntervalSeconds` | `8` | Poll interval when live events are unavailable. |
| `ops.cliPath` | `ops` | CLI used by Start/Stop/Doctor terminal commands. |

All quotas and ETAs are estimates, not promises.

## Development

```bash
npm install
npm test
npm run package
```

`npm test` compiles with TypeScript and runs the gateway client tests with Node's test runner.
