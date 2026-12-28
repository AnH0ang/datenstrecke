import { test as base, expect, type Locator, type Page } from "@playwright/test";

/** The project that the documentation walks through, and the branch that a new project opens on. */
export const PROJECT = "churn";
export const BRANCH = "first-steps";
/** The larger example. It has a use for every feature. */
export const BIKES = "bikeshare";
/** A second copy of the small example. `prod` and the first branch are never built, and other branches show what happens. */
export const UNBUILT = "playground";
/** Where the image has the Python environments of the projects. A stack without it has them somewhere on the machine. */
export const ENVIRONMENTS = "/var/cache/uv/environments";

/**
 * High enough for every entry of the sidebar. At this width, the toolbar of the canvas has room beside the inspector:
 * in a narrower window it covers the buttons for the zoom, and in a wider one the small map.
 */
const WINDOW = { width: 1340, height: 880 };
/** Another height, for a page that goes on below. */
export const resize = (page: Page, height = WINDOW.height) => page.setViewportSize({ ...WINDOW, height });

type Fixtures = {
  /** Opens a page of a project. */
  open: (path: string, env?: string, project?: string) => Promise<void>;
  /** Writes docs/images/<name>.png once `ready` shows and nothing loads or moves any more. */
  shot: (name: string, ready: Locator) => Promise<void>;
};

export const test = base.extend<Fixtures>({
  open: async ({ page }, use) => {
    await use(async (path, env = BRANCH, project = PROJECT) => {
      await resize(page);
      await page.goto(`/projects/${project}${path}?env=${env}`);
    });
  },
  shot: async ({ page }, use) => {
    await use(async (name, ready) => {
      await expect(ready).toBeVisible();
      // Nothing is pointed at.
      await page.mouse.move(0, 0);
      await expect(page.locator("[aria-busy=true]")).toHaveCount(0);
      await expect(page).toHaveScreenshot(`${name}.png`);
    });
  },
});

export { expect };
