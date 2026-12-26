# Progress — P05 auth, roles, and workspace isolation

- **Date:** 2026-12-05
- **Stage:** P05 — auth, roles, workspace isolation
- **Status:** Implemented locally; P04/P05 gate passed (`P04_P05_GATE.md`)

## What changed

### Backend (source of truth)
- `src/ops/auth/service.py`: auth store with workspaces, workspace members, auth tokens, audit events; users carry `role`, `workspace_id`, `email_verified`. Migrations and bootstrap behavior align with existing SQLite layout (`.ops/auth.db`). Legacy `meta` keys migrate to `workspace:<id>:…`.
- `src/ops/gateway/studio.py`: role checks via `_require_role`, local verification-token delivery helper (`_token_response`), new auth/member/audit/account routes (verify request/confirm, recover/reset, invite/list members, update member role, audit listing, delete account), and session responses include members scoped to the workspace where applicable.
- `src/ops/config.py`, `ops.yaml.example`: auth-related settings (verification/reset TTLs, local token delivery) documented/available as before in that area.

### Contracts and SDK
- `packages/contracts/src/index.ts`: `Role`, `ROLE_ORDER`, expanded `User`, `WorkspaceMember`, `AuditEvent`, `TokenDelivery`, invite/member role payloads, and new `API_PATHS` for P05 endpoints.
- `packages/sdk/src/index.ts`: client methods for verification, password reset, members, role updates, audit, delete account; `OpsApiError`/CSRF behavior unchanged except delete clears CSRF on success.

### React app (`apps/web`, served at `/next`)
- `src/pages/OnboardingPage.tsx`: replaces the P05 placeholder with real flows — sign-in/signup (owner bootstrap when no users), password recovery without unauthenticated token disclosure (local reset uses `ops auth reset`), signed-in account card (role, workspace id, email verified), email verification request/confirm, sign out, delete account with password confirmation, member management (invite, role assignment) for admins/owners, and audit log for admins/owners (as permitted by backend).
- `src/App.tsx`, `src/main.tsx`: `/onboarding` route wired to the page; session primed on app load.
- `src/pages/HomePage.tsx`: session card surfaces role/workspace/email verified and links to Onboarding.
- `src/lib/api.ts`: query keys for members/audit.

### Docs and tooling
- `scripts/a11y_check.mjs`: audited routes include `/onboarding` (replacing the old `/projects` placeholder).
- This file documents the stage; `docs/product/roadmap.md`, `README.md`, `PROJECT_STATUS.md` updated to reflect P05 progress (see those files).

## Verification (executed locally)

```text
npm run typecheck                 pass (all workspaces)
npm run lint                      pass
npm run test -w @ops/web          pass — 4 files, 20 tests
npm run build:web                 pass
npm run test:a11y                 pass — 46 page/width combinations incl. palette and drawer checks, 0 axe violations, 0 overflow (see build/a11y/report.json)
.venv/bin/pytest -o addopts="" -q    pass — 298 passed
```


## P05 remediation (gate)

- Password recovery no longer returns reset tokens; local recovery is documented as
  `ops auth reset --email <email>`. Authenticated email verification may still return a local token.
- Outstanding reset tokens are revoked on issue and after a successful password change; reset is
  atomic (`BEGIN IMMEDIATE`) and leaves the token usable if password-strength validation fails.
- `onboarding_get` now resolves the session before use.
- Workspace write/search require `developer`; viewer reads remain allowed.
- Studio controls/actions/paid consent are workspace-scoped; remote auth no longer depends solely
  on the bind host (configured password is enforced, proxied requests require one).
- Account deletion writes a durable `deletion_events` record before removing the user/workspace.
- `_require_role` fails closed when auth is enabled and no session exists.
- Regression coverage: `tests/unit/test_p05_auth_roles.py`, `tests/unit/test_production_hardening.py`,
  `tests/unit/test_part08_studio.py`, `tests/unit/test_part09_cli.py`, `tests/unit/test_workspace_agent.py`.

## Notes and limits

- Classic Studio (`/app`) remains the reference UI for some server settings; `/next` Onboarding covers P05 auth/roles/workspace flows as implemented in this repo.
- Release, desktop installers, and live multi-provider studies are out of scope unless explicitly requested and approved.
- Do not commit, tag, or push unless the user explicitly asks.
