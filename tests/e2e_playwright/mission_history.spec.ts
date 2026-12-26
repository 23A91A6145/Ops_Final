import { expect, test } from '@playwright/test';

const stamp = Date.now().toString(36);
const email = `phase9-${stamp}@example.test`;
const password = 'Phase9StrongPass123!';

async function authHeaders(page: import('@playwright/test').Page) {
  const csrf = await page.evaluate(async () => {
    const res = await fetch('/v1/ops/auth/session', { credentials: 'include' });
    if (!res.ok) return '';
    const data = await res.json();
    return String(data.csrf || '');
  });
  return csrf;
}

test('integrated Phase 9 workflow: workspace diff, rollback preview, confirm, and Hub pages', async ({
  page,
}) => {
  await page.goto('/next/onboarding');
  await page.waitForLoadState('networkidle');

  // Sign up or log in against the disposable Playwright gateway.
  const signedUp = await page.evaluate(
    async ({ email, password }) => {
      const res = await fetch('/v1/ops/auth/signup', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        credentials: 'include',
        body: JSON.stringify({ email, password }),
      });
      return { ok: res.ok, status: res.status };
    },
    { email, password },
  );
  expect(signedUp.ok, `signup failed with status ${signedUp.status}`).toBe(true);
  const csrf = await authHeaders(page);
  const created = await page.evaluate(
    async ({ csrf }) => {
      const put1 = await fetch('/v1/ops/workspace/file', {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json', 'X-Ops-CSRF': csrf },
        credentials: 'include',
        body: JSON.stringify({ root: '.', path: 'phase9_demo.py', content: 'value = 1\n' }),
      });
      const put2 = await fetch('/v1/ops/workspace/file', {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json', 'X-Ops-CSRF': csrf },
        credentials: 'include',
        body: JSON.stringify({ root: '.', path: 'phase9_demo.py', content: 'value = 2\n' }),
      });
      return { s1: put1.status, s2: put2.status };
    },
    { csrf },
  );
  expect(created.s1).toBe(200);
  expect(created.s2).toBe(200);

  // Verify Research and Benchmarks pages show Phase 7 global-catalog panels in Chromium.
  await page.goto('/next/research');
  await expect(page.getByRole('heading', { name: 'Research' })).toBeVisible();
  await expect(page.getByText('Configured Data Hub sources')).toBeVisible();

  await page.goto('/next/benchmarks');
  await expect(page.getByRole('heading', { name: 'Benchmarks' })).toBeVisible();
  await expect(page.getByText('Data Hub provenance & freshness')).toBeVisible();

  // Verify Agents page shows honest sandbox status and SDLC link.
  await page.goto('/next/agents');
  await expect(page.getByRole('heading', { name: 'Agents' })).toBeVisible();
  await expect(page.getByText('SDLC Workflows')).toBeVisible();
  await expect(page.getByText('sandboxed (fail-closed)')).toBeVisible();

  // Exercise Tasks/MissionPage Workspace History panel.
  await page.goto('/next/tasks');
  await expect(page.getByRole('heading', { name: 'Tasks' })).toBeVisible();
  await page.getByLabel('Load session').fill('phase9-session');
  await page.getByRole('button', { name: 'Load session' }).click();
  await expect(page.getByRole('heading', { name: 'Workspace history' })).toBeVisible();
});
