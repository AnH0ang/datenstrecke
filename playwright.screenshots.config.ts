import { defineConfig } from "@playwright/test";

import studio from "./playwright.config";

// Takes the pictures of the documentation from a running stack, and writes them to docs/images.
export default defineConfig({
  testDir: "./tests/screenshots",
  outputDir: "./tests/screenshots/.results",
  snapshotPathTemplate: "docs/images/{arg}{ext}",
  updateSnapshots: "changed",
  fullyParallel: true,
  workers: 4,
  timeout: 120_000,
  expect: { timeout: 30_000, toHaveScreenshot: { scale: "device" } },
  reporter: "list",
  use: {
    baseURL: studio.use?.baseURL,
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
      use: { storageState: "tests/screenshots/.state.json" },
    },
  ],
});
