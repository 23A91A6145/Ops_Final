# Explicit exclusions (P01)

These are deliberate product boundaries. Do not implement them without a new decision record and
user approval.

## Commercial and organisational

- Payment processing, subscriptions, invoicing, or billing systems.
- Multi-tenant SaaS, tenant billing isolation, or hosted accounts.
- Marketplace for agents, prompts, or models.
- Training, fine-tuning, or distilling models.
- Reselling or proxying provider access as a commercial service.

## Provider behaviour

- Automatic creation or rotation of accounts/keys to bypass rate limits.
- Silent fallback from a free request to a paid provider.
- Circumventing provider terms, quotas, or geographic restrictions.
- Scraping authenticated provider data or using undocumented private APIs.

## Execution and automation

- Unsupervised arbitrary host shell execution.
- Running untrusted code without a verified isolation boundary.
- Automatic publishing/deployment to third-party infrastructure.
- Automatic remote Git operations (push/force-push) without explicit approval.
- Bypassing approval gates for high-risk diffs.

## Security shortcuts

- Storing secrets in the browser, repo, logs, telemetry, or exports.
- Disabling CSRF, `Host`/`Origin` checks, or auth to simplify development.
- Claiming sandbox security without validating the boundary.
- Trusting model output, uploads, web content, or tool output as instructions.

## Product scope (for now)

- Native iOS/Android apps.
- Real-time multi-user collaboration/CRDT editing.
- Full IDE replacement (debugger, language servers, extensions marketplace).
- Model training/evaluation leaderboard claims.
- Benchmark superiority or "production-ready SaaS" claims without evidence.

## Legal and branding

- Copying proprietary code, assets, branding, or documentation from OpenCode, Codex, Cursor,
  Antigravity, or any other product.
- Using third-party trademarks in a way that implies endorsement or affiliation.

## Grounds for revisiting

A new ADR and explicit user approval are required to add any excluded capability, with a security
review, tests, and documentation update.
