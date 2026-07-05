import { defineConfig, devices } from "@playwright/test";

/** Browser-level E2E for the Web workbench + PWA (E8-T10, V1.1 §9). The specs
 * stub the comm API (and SSE) via route interception, so they run against a
 * built console without the full backend. CI builds then runs this. */
const PORT = process.env.PW_PORT ?? "3100";
const BASE_URL = `http://localhost:${PORT}`;

export default defineConfig({
  testDir: "./e2e",
  fullyParallel: true,
  forbidOnly: !!process.env.CI,
  retries: process.env.CI ? 1 : 0,
  reporter: process.env.CI ? "line" : "list",
  use: {
    baseURL: BASE_URL,
    trace: "on-first-retry",
  },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
  webServer: {
    command: `npx next start -p ${PORT}`,
    url: BASE_URL,
    timeout: 120_000,
    reuseExistingServer: !process.env.CI,
  },
});
