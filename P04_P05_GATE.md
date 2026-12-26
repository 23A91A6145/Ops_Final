# P04/P05 review gate

- **Date:** 2026-12-05
- **Scope:** P04 design system/parity shell and P05 auth, roles, workspace isolation
- **Result:** **PASS locally** — do not start P06 until this gate is acknowledged.
- **Release state:** No commit, tag, push, deploy, or published artifact was created.

## Gate evidence

| Check | Command | Result |
|---|---|---|
| Python tests | `.venv/bin/pytest -o addopts="" -q` | **298 passed** |
| Python lint | `.venv/bin/ruff check .` | pass |
| Python format | `.venv/bin/ruff format --check .` | pass (376 files formatted) |
| Python types | `.venv/bin/mypy src/ops` | pass (121 source files) |
| Web types | `npm run typecheck` | pass (all workspaces) |
| Web lint | `npm run lint` | pass (`@ops/web`, 0 errors) |
| Web tests | `npm test` | **20 passed** (4 files) |
| Web build | `npm run build:web` | pass |
| Browser/a11y smoke | `npm run test:a11y` with local mock gateway on `127.0.0.1:8787` | **46 page/width combos**, 0 axe violations, 0 horizontal overflow |
| Docs site | `.venv/bin/python scripts/build_docs_site.py` | pass (34 pages) |

Axe/overflow report: `build/a11y/report.json`. The a11y run included the command palette
at 768 px and the mobile navigation drawer at 360 px.

## P04 completed evidence

- Shell: grouped navigation, mobile focus-trapped drawer, skip link, sticky header, breadcrumbs,
  notification menu, user menu, toast provider, command palette, resizable persisted rail/editor.
- Design system primitives include tab arrow-key navigation and field error/hint association.
- Tests cover breadcrumbs, palette nav-first ordering, appearance commands, Escape handling,
  clipboard/toast behavior, tab arrows, mobile focus restoration, rail persistence, and field
  error association.
- Monaco workers are bundled locally; no CDN dependency.

## P05 fixes closed in this gate

| Finding | Fix | Regression evidence |
|---|---|---|
| Unauthenticated password-reset token disclosure | `/v1/ops/auth/recover` never returns a reset token; response is generic and points local users to `ops auth reset --email <email>` | `test_api_verification_recovery_and_roles` asserts no `token` in response |
| `onboarding_get` NameError | Assigns `session` before use | `test_dashboard_onboarding_settings_and_actions` GETs onboarding |
| Workspace write/search missing RBAC | Writes and searches require `developer`; reads remain session-gated | `test_api_viewer_is_read_only` asserts 403 for write/search, 200 for tree |
| Remote auth inferred from bind host | Password is enforced whenever configured; non-loopback/proxied requests require a configured password independent of bind host | `test_remote_auth_policy_is_not_inferred_from_bind_host` |
| Studio controls global/unscoped | Session controls, actions, and paid consent are scoped by workspace | `test_api_studio_controls_are_workspace_scoped` |
| Deletion erases audit trail | Durable `deletion_events` record is written before account/workspace removal; workspace audit purge no longer erases the deletion record | `test_account_deletion_removes_sessions_and_scoped_data` asserts preserved deletion event |
| Multiple reset tokens remain valid | Issuing a token deletes prior tokens for that purpose; password change deletes all auth tokens | `test_reset_tokens_are_revoked_on_issue_and_successful_reset` |
| Reset consume and password change separate | Password reset validates the token, updates credentials, revokes sessions/tokens, and audits in one `BEGIN IMMEDIATE` transaction | Same test covers weak-password rollback and successful reset |
| `_require_role` fails open on `None` | Raises `401` when auth is enabled and no session exists; local auth-disabled mode still works | Viewer/owner API tests |

## Remaining non-blocking risks

- Medium-severity items in `SECURITY_GAP_ANALYSIS.md` were closed locally during P06.2 (P06
  gate accepted 2026-12-18); no external penetration test or certification was performed.
- No live multi-provider or paid-provider smoke test was run; mock providers are used.
- PostgreSQL runtime and migration up/down are not verified yet (P06 scope).
- Desktop native `cargo check`/packaging remains blocked by missing GTK/WebKit/GObject libraries.
- Windows/macOS runners, signing, release artifacts, and published studies are not available here.
- This is local verification, not a penetration test or production certification.

## Next

Acknowledge this gate, then start **P06: migration-backed unified data ownership**. Do not begin
P06 before acknowledgment.
