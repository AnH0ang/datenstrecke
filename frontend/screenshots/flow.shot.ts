import type { Page } from "@playwright/test";

import { BRANCH, expect, test, UNBUILT } from "./fixtures";

/** The card of a data node or of a transform. */
const card = (page: Page, name: string) => page.locator(`.react-flow__node[data-id="${name}"]`);
const inspector = (page: Page) => page.getByRole("complementary", { name: "Inspector" });

test("build plan", async ({ page, shot }) => {
  await page.goto(`/projects/${UNBUILT}?env=${BRANCH}`);
  await page.getByRole("button", { name: "Build", exact: true }).click();
  // Nothing is built yet, so every step of the plan has work to do.
  await shot("build-plan", page.getByRole("button", { name: /^Build \d+ steps$/ }));
});

test.describe("canvas", () => {
  test.beforeEach(async ({ open, page }) => {
    await open("");
    await expect(page.getByRole("button", { name: "Check passed" })).toBeVisible();
  });

  test("selected data node", async ({ page, shot }) => {
    await card(page, "features").click();
    await shot("flow-canvas", inspector(page).getByRole("tab", { name: "Settings" }));

    await inspector(page).getByRole("tab", { name: "Checks" }).click();
    await shot("node-checks", inspector(page).getByRole("button", { name: "Add check" }));

    await page.keyboard.press("ControlOrMeta+k");
    await shot("command-bar", page.getByRole("option", { name: "Preview the selection" }));
  });

  test("add menu", async ({ page, shot }) => {
    await page.getByRole("toolbar", { name: "Canvas" }).getByRole("button", { name: "Add", exact: true }).click();
    // The menu has the groups Data and Transforms. sync is its last entry.
    await shot("add-node", page.getByRole("menuitem", { name: /^sync/ }));
  });

  test("save", async ({ page, shot }) => {
    await card(page, "churn_by_plan").click();
    const description = inspector(page).getByLabel("Description");
    await description.fill("Churn rate per plan, for the weekly report.");
    // The form takes an edit when the field loses the focus.
    await description.press("Tab");
    await page.getByRole("button", { name: /^Save/ }).click();
    await page.getByLabel("Message").fill("Describe churn_by_plan");
    await shot("save-dialog", page.getByRole("dialog"));
  });
});
