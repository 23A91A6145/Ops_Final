import { defineConfig } from '@playwright/test';

const port = Number(process.env.OPS_E2E_PORT ?? 4321);
const baseURL = process.env.OPS_E2E_BASE_URL ?? `http://127.0.0.1:${port}`;
const executablePath = process.env.PLAYWRIGHT_EXECUTABLE_PATH;

export default defineConfig({
  testDir: './tests/e2e_playwright',
  timeout: 90_000,
  expect: { timeout: 15_000 },
  fullyParallel: false,
  workers: 1,
  retries: process.env.CI ? 1 : 0,
  reporter: [['list'], ['html', { outputFolder: 'build/playwright-report', open: 'never' }]],
  use: {
    baseURL,
    trace: 'retain-on-failure',
    screenshot: 'only-on-failure',
    launchOptions: {
      ...(executablePath ? { executablePath } : {}),
      args: ['--no-sandbox', '--disable-dev-shm-usage'],
    },
    chromiumSandbox: false,
  },
  webServer: process.env.OPS_E2E_BASE_URL
    ? undefined
    : {
        command: 'bash scripts/playwright_server.sh',
        url: `${baseURL}/healthz`,
        reuseExistingServer: false,
        timeout: 120_000,
      },
  outputDir: 'build/playwright-results',
});
