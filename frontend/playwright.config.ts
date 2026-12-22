import { defineConfig, devices } from '@playwright/test';

/**
 * End-to-end tests of the web app, against a stack that is already running
 * (`docker compose --profile app up`). They make accounts, classes and decks of
 * their own, so they need no content and clash with none.
 */
export default defineConfig({
  testDir: 'e2e',
  fullyParallel: true,
  forbidOnly: Boolean(process.env.CI),
  retries: 0,
  reporter: process.env.CI ? [['github'], ['list']] : 'list',
  use: {
    baseURL: process.env.E2E_BASE_URL ?? 'http://localhost:3000',
    locale: 'en-US',
    // Requests are held back in one test, which a service worker would hide.
    serviceWorkers: 'block',
    trace: 'retain-on-failure',
  },
  projects: [{ name: 'chromium', use: { ...devices['Desktop Chrome'] } }],
});
