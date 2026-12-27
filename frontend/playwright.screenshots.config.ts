import { defineConfig } from "@playwright/test";
import { existsSync } from "node:fs";
import { fileURLToPath } from "node:url";

// The setup signs in with the administrator from the .env of the running stack.
const env = fileURLToPath(new URL("../.env", import.meta.url));
if (existsSync(env)) process.loadEnvFile(env);

// Takes the pictures of the documentation from a running stack, and writes them to docs/images.
export default defineConfig({
  testDir: "./screenshots",
  outputDir: "./screenshots/.results",
  snapshotPathTemplate: "../docs/images/{arg}{ext}",
  updateSnapshots: "changed",
  fullyParallel: true,
  workers: 4,
  timeout: 120_000,
  expect: { timeout: 30_000, toHaveScreenshot: { scale: "device" } },
  reporter: "list",
  use: {
    baseURL: process.env.DATENSTRECKE_URL ?? `http://localhost:${process.env.DATENSTRECKE_PORT ?? 8080}`,
    viewport: { width: 1280, height: 800 },
    deviceScaleFactor: 2,
    colorScheme: "light",
    locale: "en-GB",
  },
  projects: [
    { name: "setup", testMatch: "**/setup.ts" },
    {
      name: "pages",
      testMatch: "**/*.shot.ts",
      dependencies: ["setup"],
      use: { storageState: "screenshots/.state.json" },
    },
  ],
});
