import { defineConfig } from "@playwright/test";

import studio from "./playwright.config";

const pages = { dependencies: ["setup"], use: { storageState: "screenshots/.state.json" } };

// Takes the pictures of the documentation and of the website from a running stack.
export default defineConfig({
  testDir: "./screenshots",
  outputDir: "./screenshots/.results",
  snapshotPathTemplate: "../../docs/images/{arg}{ext}",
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
    { ...pages, name: "pages", testMatch: "**/*.shot.ts", testIgnore: "**/website.shot.ts" },
    {
      ...pages,
      name: "website",
      testMatch: "**/website.shot.ts",
      snapshotPathTemplate: "../website/src/images/{arg}{ext}",
    },
  ],
});
