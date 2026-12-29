import { defineConfig, devices } from "@playwright/test";
import { existsSync } from "node:fs";
import { fileURLToPath } from "node:url";

// The tests run against a running stack and sign in with the administrator from its .env.
const env = fileURLToPath(new URL(".env", import.meta.url));
if (existsSync(env)) process.loadEnvFile(env);

export default defineConfig({
  testDir: "./tests/e2e",
  outputDir: "./tests/e2e/.results",
  fullyParallel: true,
  forbidOnly: Boolean(process.env.CI),
  retries: process.env.CI ? 1 : 0,
  workers: 4,
  timeout: 90_000,
  expect: { timeout: 15_000 },
  reporter: [["list"]],
  use: {
    baseURL: process.env.DATENSTRECKE_URL ?? `http://localhost:${process.env.DATENSTRECKE_PORT ?? 8080}`,
    viewport: { width: 1440, height: 900 },
    actionTimeout: 10_000,
    screenshot: "only-on-failure",
    trace: "retain-on-failure",
  },
  projects: [
    { name: "setup", testMatch: /setup\.ts/, teardown: "teardown" },
    { name: "teardown", testMatch: /teardown\.ts/, use: { storageState: "tests/e2e/.state.json" } },
    {
      name: "studio",
      dependencies: ["setup"],
      use: {
        ...devices["Desktop Chrome"],
        viewport: { width: 1440, height: 900 },
        storageState: "tests/e2e/.state.json",
      },
    },
  ],
});
