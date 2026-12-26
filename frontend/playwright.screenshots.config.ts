import { defineConfig, devices } from "@playwright/test";
import { existsSync } from "node:fs";
import { fileURLToPath } from "node:url";

// Takes the screenshots of the documentation from a running stack. It signs in with the administrator from .env.
const env = fileURLToPath(new URL("../.env", import.meta.url));
if (existsSync(env)) process.loadEnvFile(env);

const STATE = "screenshots/.state.json";
// Half the width of a page of the documentation at two device pixels, so that text stays sharp and readable.
const screen = { viewport: { width: 1280, height: 800 }, deviceScaleFactor: 2 };

export default defineConfig({
  testDir: "./screenshots",
  outputDir: "./screenshots/.results",
  fullyParallel: false,
  workers: 1,
  timeout: 600_000,
  expect: { timeout: 20_000 },
  reporter: [["list"]],
  use: {
    baseURL: process.env.DATENSTRECKE_URL ?? `http://localhost:${process.env.DATENSTRECKE_PORT ?? 8080}`,
    actionTimeout: 15_000,
    colorScheme: "light",
    locale: "en-GB",
  },
  projects: [
    { name: "setup", testMatch: /setup\.ts/, use: { ...devices["Desktop Chrome"], ...screen } },
    {
      name: "docs",
      testMatch: /capture\.ts/,
      dependencies: ["setup"],
      use: { ...devices["Desktop Chrome"], ...screen, storageState: STATE },
    },
  ],
});
