# Support

## Where to look first

| Question | Read |
|---|---|
| Install or first run | `docs/guides/quickstart.md`, `docs/ACTION_PLAN.md` |
| Add a provider or key | `docs/guides/provider-onboarding.md`, `docs/guides/secrets.md` |
| Connect a coding agent | `docs/guides/connect-agents.md` |
| Routing, quotas, deadlines | `docs/guides/routing.md`, `docs/guides/deadline.md` |
| Privacy | `docs/guides/privacy.md` |
| Something is broken | `docs/guides/troubleshooting.md`, `docs/OPERATOR_RUNBOOK.md` |
| Common questions | `docs/FAQ.md` |
| Release or packaging | `docs/RELEASE_CHECKLIST.md` |

## Diagnostics you can share safely

```bash
ops doctor
ops doctor --preview
ops version
ops status
ops logs
```

`ops doctor --preview` shows what a redacted bundle contains. Use `--bundle` to write a zip, then
inspect it before sharing. Bundles are redacted, but check anyway.

Never share:

- API keys, `.env`, tokens, or keyring exports
- private source code or prompts
- account emails or provider console screenshots

## Reporting a bug

Open an issue with:

1. What you expected and what happened.
2. The exact command and its output (redacted).
3. `ops version`, OS, Python version, and client (OpenCode/Cline/Continue/Aider).
4. Whether `ops start --mock` reproduces it.

## Reporting a security issue

Follow `SECURITY.md`. Do not open a public issue. Include a minimal reproduction and the affected
version. Do not include real keys.

## Commercial, partnership, or press

Use the project mailbox once it is set. Until then, route through the repository owner. Do not
promise a benchmark result, users, revenue, or a valuation.
