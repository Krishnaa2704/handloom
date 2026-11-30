import { defineConfig, devices } from "@playwright/test";

/**
 * Storefront smoke suite. Runs against servers you start yourself (seeded database):
 *   E2E_BASE_URL   site under test (default http://localhost:3109)
 *   E2E_CHROMIUM   optional Chromium executable when the bundled browser isn't found
 * Run with `npm run e2e`.
 */
const baseURL = process.env.E2E_BASE_URL ?? "http://localhost:3109";
const executablePath = process.env.E2E_CHROMIUM || undefined;

export default defineConfig({
  testDir: "./e2e",
  timeout: 60_000,
  expect: { timeout: 15_000 },
  fullyParallel: true,
  workers: process.env.CI ? 2 : 4,
  retries: process.env.CI ? 1 : 0,
  reporter: process.env.CI ? [["list"], ["html", { open: "never" }]] : "list",
  use: {
    baseURL,
    trace: "off",
    screenshot: "only-on-failure",
    launchOptions: executablePath ? { executablePath } : {},
  },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
});
