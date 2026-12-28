import type { Page } from "@playwright/test";

import { BRANCH, expect, test, UNBUILT } from "./fixtures";

/** The card of a dataset or of a transform. */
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

  test("selected dataset", async ({ page, shot }) => {
    await card(page, "features").click();
    await shot("flow-canvas", inspector(page).getByRole("tab", { name: "Settings" }));

    await inspector(page).getByRole("tab", { name: "Checks" }).click();
    // Higher than the other pictures, so that the last results are on it.
    await page.setViewportSize({ width: 1280, height: 900 });
    await shot("node-checks", inspector(page).getByRole("button", { name: "Add check" }));
    await page.setViewportSize({ width: 1280, height: 800 });

    await page.keyboard.press("ControlOrMeta+k");
    await shot("command-bar", page.getByRole("option", { name: "Preview the selection" }));
  });

  test("add a transform after a dataset", async ({ page, shot }) => {
    await page.getByRole("button", { name: "Add a transform after features", exact: true }).click();
    await shot("add-after", page.getByRole("tab", { name: "Suggested" }));
  });

  test("add menu", async ({ page, shot }) => {
    await page.getByRole("toolbar", { name: "Canvas" }).getByRole("button", { name: "Add", exact: true }).click();
    await shot("add-node", page.getByRole("option", { name: /^dataset/ }));
  });

  test("a join as a node", async ({ page, shot }) => {
    await page.getByRole("button", { name: "Add a transform after customers", exact: true }).click();
    await page.getByRole("tab", { name: "Combine" }).click();
    await page
      .getByRole("option", { name: /^join\b/ })
      .first()
      .click();
    await inspector(page).getByRole("combobox").filter({ hasText: "Choose a table" }).click();
    await page
      .getByRole("option", { name: /^activity\b/ })
      .first()
      .click();
    await inspector(page).getByRole("button", { name: "customer_id", exact: true }).click();
    await inspector(page).getByRole("switch", { name: "Send the ones from here to a dataset of their own" }).click();
    await expect(page.getByRole("button", { name: "Check passed" })).toBeVisible();
    await page.getByRole("button", { name: "Fit the graph" }).click();
    await shot("join-node", inspector(page).getByText("customers_unmatched").first());
  });

  test("typed table", async ({ page, shot }) => {
    await page.evaluate(() => {
      const data = new DataTransfer();
      data.setData(
        "text/plain",
        "plan\tprice\tsince\nbasic\t9.5\t2024-01-01\nplus\t19\t2024-01-01\npro\t49\t2025-06-01",
      );
      const paste = { clipboardData: data, bubbles: true, cancelable: true };
      document.body.dispatchEvent(new ClipboardEvent("paste", paste));
    });
    const dialog = page.getByRole("dialog");
    await dialog.getByLabel("Name", { exact: true }).fill("plan_prices");
    await shot("typed-table", dialog.getByRole("button", { name: "Add the table" }));
  });

  test("rename a column", async ({ page, shot }) => {
    await card(page, "features").click();
    await inspector(page).getByRole("tab", { name: "Schema" }).click();
    await inspector(page).getByRole("button", { name: "tenure_days", exact: true }).click();
    const dialog = page.getByRole("dialog");
    await dialog.getByLabel("New name").fill("days_as_customer");
    await shot("column-rename", dialog.getByRole("button", { name: /^Replace \d+ places$/ }));
  });

  test("notes, hidden and disabled", async ({ page, shot }) => {
    await card(page, "churn_by_plan").click();
    await page.keyboard.press("d");
    await card(page, "features_binned").click();
    await page.keyboard.press("]");
    await page.keyboard.press("n");
    await page
      .getByLabel("Text of the note")
      .fill("The model reads this one.\nAsk the retention team before you change the bins.");
    await page.keyboard.press("Escape");
    await page.getByRole("button", { name: "Close the pane" }).click();
    await page.getByRole("button", { name: "Fit the graph" }).click();
    await page.locator("[data-canvas] .react-flow__pane").click({ position: { x: 20, y: 300 } });
    await expect(page.getByRole("button", { name: "Check passed" })).toBeVisible();
    await shot("canvas-views", page.getByRole("button", { name: /^Show the \d+ nodes after features_binned$/ }));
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
