import { expect, test } from '@playwright/test';

const stamp = Date.now().toString(36);
const email = `playwright-${stamp}@example.test`;
const password = 'PlaywrightPass123!';
const workflowTitle = `Playwright Workflow ${stamp}`;
const memoryContent = `Playwright memory ${stamp}`;

async function csrfToken(page) {
  return page.evaluate(async () => {
    const response = await fetch('/v1/ops/auth/session', { credentials: 'include' });
    if (!response.ok) return '';
    const data = await response.json();
    return String(data.csrf || '');
  });
}

async function op(page, path, method = 'GET', body) {
  const token = await csrfToken(page);
  return page.evaluate(
    async ({ path, method, body, token }) => {
      const headers = { Accept: 'application/json' };
      if (body !== undefined) headers['Content-Type'] = 'application/json';
      if (method !== 'GET' && token) headers['X-Ops-CSRF'] = token;
      const response = await fetch(path, {
        method,
        headers,
        credentials: 'include',
        body: body === undefined ? undefined : JSON.stringify(body),
      });
      let data = null;
      try {
        data = await response.json();
      } catch {
        data = null;
      }
      return { status: response.status, data };
    },
    { path, method, body, token },
  );
}

test('onboarding workflows memory and auth survive a real browser flow', async ({ page }) => {
  await page.goto('/app/');
  await expect(page.locator('#authForm')).toBeVisible();
  await page.locator('#authForm input[name="email"]').fill(email);
  await page.locator('#authForm input[name="password"]').fill(password);
  await page.locator('#authForm input[name="password2"]').fill(password);
  await page.locator('#authForm button[type="submit"]').click();
  await expect(page).toHaveURL(/#\/onboarding/);

  const completed = await op(page, '/v1/ops/studio/onboarding', 'PUT', {
    completed: true,
    mode: 'free_only',
    provider: 'mock',
    ollama_model: 'mock-model',
    agent: 'opencode',
    privacy_ack: true,
    self_test: 'passed',
  });
  expect(completed.status).toBe(200);
  expect(completed.data?.onboarding?.completed).toBe(true);

  const noCsrf = await page.evaluate(async () => {
    const response = await fetch('/v1/ops/auth/logout', {
      method: 'POST',
      credentials: 'include',
      headers: { 'Content-Type': 'application/json' },
      body: '{}',
    });
    return response.status;
  });
  expect(noCsrf).toBe(403);

  const invalid = await op(page, '/v1/ops/studio/onboarding', 'PUT', { mode: 'not-a-mode' });
  expect(invalid.status).toBeGreaterThanOrEqual(400);

  await page.goto('/app/#/workflows');
  await expect(page.locator('#workflowCreateForm')).toBeVisible();
  await page.locator('#workflowCreateForm input[name="title"]').fill(workflowTitle);
  await page.locator('#workflowCreateForm input[name="root"]').fill('.');
  await page.locator('#workflowCreateForm textarea[name="goal"]').fill('Verify browser workflow persistence.');
  await page.locator('#workflowCreateForm button[type="submit"]').click();
  await expect(page.getByText(workflowTitle).first()).toBeVisible();

  const workflows = await op(page, '/v1/ops/workflows');
  expect(workflows.status).toBe(200);
  const workflow = workflows.data?.workflows?.find((item) => item.title === workflowTitle);
  expect(workflow?.workflow_id).toBeTruthy();
  const workflowId = workflow.workflow_id;

  const task = await op(page, `/v1/ops/workflows/${workflowId}/tasks`, 'POST', {
    title: 'Check release readiness',
    stage: 'verification',
  });
  expect(task.status).toBe(200);

  const gate = await op(page, `/v1/ops/workflows/${workflowId}/gates`, 'POST', {
    name: 'verification',
    risk: 'medium',
    summary: 'Staging deploy approval is external.',
  });
  expect(gate.status).toBe(200);
  const gateId = gate.data?.gates?.at(-1)?.gate_id ?? gate.data?.gate?.gate_id;
  expect(gateId).toBeTruthy();

  const readinessBefore = await op(page, `/v1/ops/workflows/${workflowId}/release-readiness`);
  expect(readinessBefore.status).toBe(200);
  expect(readinessBefore.data?.deployment_executed).toBe(false);

  const decision = await op(page, `/v1/ops/workflows/${workflowId}/gates/${gateId}/decision`, 'POST', {
    decision: 'approve',
    note: 'Approved for planning evidence.',
  });
  expect(decision.status).toBe(200);

  await page.goto('/app/#/memory');
  await expect(page.locator('#memoryAddForm')).toBeVisible();
  await page.locator('#memoryAddForm textarea[name="content"]').fill(memoryContent);
  await page.locator('#memoryAddForm button[type="submit"]').click();
  await expect(page.getByText(memoryContent).first()).toBeVisible();

  await page.goto('/next/workflows');
  await expect(page.getByTestId('workflow-create-form')).toBeVisible();
  const reactTitle = `React Workflow ${stamp}`;
  await page.getByTestId('workflow-title').fill(reactTitle);
  await page.getByTestId('workflow-root').fill('.');
  await page.getByTestId('workflow-goal').fill('Verify React browser workflow persistence.');
  await page.getByTestId('workflow-create-submit').click();
  await expect(page.getByText(reactTitle).first()).toBeVisible();

  await page.goto('/next/memory');
  await expect(page.getByTestId('memory-add-form')).toBeVisible();
  const reactMemory = `React memory ${stamp}`;
  await page.getByTestId('memory-content').fill(reactMemory);
  await page.getByTestId('memory-add-submit').click();
  await expect(page.getByText(reactMemory).first()).toBeVisible();

  await page.goto('/next/models');
  await expect(page.getByRole('heading', { name: 'Models' })).toBeVisible();
  await expect(page.getByRole('heading', { name: 'mock', exact: true }).first()).toBeVisible();
  await expect(page.getByText('Model catalogue')).toBeVisible();

  await page.goto('/next/planner');
  await expect(page.getByRole('heading', { name: 'Planner' })).toBeVisible();
  await page.getByRole('textbox', { name: 'Task' }).fill('Verify the React planner end to end.');
  await page.getByRole('button', { name: 'Generate plan' }).click();
  await expect(page.getByRole('heading', { name: 'Schedule' })).toBeVisible();
  await expect(page.getByText('Paid boundary')).toBeVisible();

  await page.goto('/next/activity');
  await expect(page.getByRole('heading', { name: 'Activity' })).toBeVisible();
  await expect(page.getByText('Savings estimate')).toBeVisible();
  await page.getByRole('button', { name: 'Enable telemetry opt-in' }).click();
  await expect(page.getByRole('button', { name: 'Build preview' })).toBeVisible();
  await page.getByRole('button', { name: 'Build preview' }).click();
  await expect(page.getByText(/ops\.telemetry-preview\.v1/).first()).toBeVisible();

  await page.goto('/next/extensions');
  await expect(page.getByRole('heading', { name: 'Extensions' })).toBeVisible();
  await expect(page.getByRole('heading', { name: 'VS Code extension' })).toBeVisible();
  await expect(page.getByRole('heading', { name: 'Desktop shell' })).toBeVisible();

  await page.goto('/next/projects');
  await expect(page.getByTestId('project-create-form')).toBeVisible();
  const projectName = `Playwright Project ${stamp}`;
  await page.getByTestId('project-name').fill(projectName);
  await page.getByTestId('project-root').fill('.');
  await page.getByTestId('project-description').fill('Verify React project lifecycle.');
  await page.getByTestId('project-create-submit').click();
  await expect(page.getByTestId('project-detail')).toContainText(projectName);
  await page.getByTestId('project-archive').click();
  await expect(page.getByTestId('project-detail')).toHaveCount(0);
  await page.getByRole('button', { name: 'Show archived' }).click();
  await expect(page.getByTestId('project-detail')).toContainText('archived');
  await page.getByTestId('project-restore').click();
  await expect(page.getByTestId('project-detail')).toContainText('active');

  await page.goto('/next/usage');
  await expect(page.getByRole('heading', { name: 'Usage & Quotas' })).toBeVisible();

  await page.goto('/next/optimizer');
  await expect(page.getByRole('heading', { name: 'Model Optimizer' })).toBeVisible();

  await page.goto('/next/providers');
  await expect(page.getByRole('heading', { name: 'Providers' })).toBeVisible();

  await page.goto('/next/benchmarks');
  await expect(page.getByRole('heading', { name: 'Benchmarks' })).toBeVisible();

  await page.goto('/next/research');
  await expect(page.getByRole('heading', { name: 'Research' })).toBeVisible();
  await page.getByLabel('Query').fill('Document quota reset windows.');
  await page.getByLabel('Documentation URL').fill('https://example.com/docs');
  await page.getByRole('button', { name: 'Run research' }).click();
  await expect(page.getByText('Safety boundary')).toBeVisible();

  await page.goto('/next/agents');
  await expect(page.getByRole('heading', { name: 'Agents' })).toBeVisible();
  await expect(page.getByRole('heading', { name: 'Orchestrator' })).toBeVisible();

  await page.goto('/next/security');
  await expect(page.getByRole('heading', { name: 'Security' })).toBeVisible();
  await expect(page.getByText('Privacy & spend controls')).toBeVisible();

  await page.goto('/next/workspace');
  await expect(page.getByRole('heading', { name: 'Coding Workspace' })).toBeVisible();
  await expect(page.getByText('Workspace tools')).toBeVisible();

  const logout = await op(page, '/v1/ops/auth/logout', 'POST', {});
  expect(logout.status).toBe(200);
  await page.goto('/next/workflows');
  await expect(page).toHaveURL(/\/next\/onboarding/);

  const login = await page.evaluate(
    async ({ email, password }) => {
      const response = await fetch('/v1/ops/auth/login', {
        method: 'POST',
        credentials: 'include',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ email, password }),
      });
      return response.status;
    },
    { email, password },
  );
  expect(login).toBe(200);
  const session = await op(page, '/v1/ops/auth/session');
  expect(session.status).toBe(200);
});
