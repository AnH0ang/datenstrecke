import { test as base, expect, type Locator } from "@playwright/test";

/** The project that the documentation walks through, and the branch that a new project opens on. */
export const PROJECT = "churn";
export const BRANCH = "first-steps";
/** A second copy of the example that is never built. */
export const UNBUILT = "playground";

type Fixtures = {
  /** Opens a page of the project. */
  open: (path: string, env?: string) => Promise<void>;
  /** Writes docs/images/<name>.png once `ready` shows and nothing loads or moves any more. */
  shot: (name: string, ready: Locator) => Promise<void>;
};

export const test = base.extend<Fixtures>({
  open: async ({ page }, use) => {
    await use(async (path, env = BRANCH) => {
      await page.goto(`/projects/${PROJECT}${path}?env=${env}`);
    });
  },
  shot: async ({ page }, use) => {
    await use(async (name, ready) => {
      await expect(ready).toBeVisible();
      await expect(page.locator("[aria-busy=true]")).toHaveCount(0);
      await expect(page).toHaveScreenshot(`${name}.png`);
    });
  },
});

export { expect };
