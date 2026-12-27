import { defineConfig, devices } from "@playwright/test";

import { ADMIN_STATE } from "./e2e/accounts";

const CI = Boolean(process.env.CI);

// The tests run against the stack of docker-compose.e2e.yml, which `just e2e` starts first.
export default defineConfig({
  testDir: "./e2e",
  outputDir: "./e2e/.results",
  fullyParallel: true,
  forbidOnly: CI,
  retries: CI ? 1 : 0,
  workers: 2, // More only wait for each other: the stack runs four checks, plans and previews at a time.
  timeout: 180_000,
  globalTimeout: CI ? 20 * 60_000 : 0,
  expect: { timeout: 30_000 }, // A check, a plan and a preview each start a Python process on a worker.
  reporter: [[CI ? "github" : "list"], ["html", { open: "never" }]],
  use: {
    ...devices["Desktop Chrome"],
    viewport: { width: 1440, height: 900 },
    baseURL: `https://localhost:${process.env.E2E_PORT ?? 8443}`,
    ignoreHTTPSErrors: true, // Caddy signs the certificate of the stack itself.
    actionTimeout: 30_000,
    screenshot: "only-on-failure",
    trace: "retain-on-failure",
  },
  projects: [
    { name: "setup", testMatch: /setup\.ts/ },
    { name: "studio", dependencies: ["setup"], use: { storageState: ADMIN_STATE } },
  ],
});
