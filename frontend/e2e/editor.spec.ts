import { expect, type Page, test } from "@playwright/test";

import { branch, PROJECT } from "./project";

const card = (page: Page, name: string) => page.locator(`.react-flow__node[data-id="${name}"]`);
const edge = (page: Page, id: string) => page.locator(`.react-flow__edge[data-id^="${id}"]`);

async function open(page: Page, name: string, flow = "features") {
  await page.goto(`/projects/${PROJECT}?env=${name}&flow=flows/${flow}.yaml`);
  await expect(card(page, "features")).toBeVisible();
}

test("add, connect, delete, undo, save and build", async ({ page, request }) => {
  await branch(request, "editor");
  await open(page, "editor");

  // Add a node that reads nothing yet. The check says so.
  await page.getByRole("button", { name: "Add node" }).click();
  await page.getByRole("menuitem", { name: /^query/ }).click();
  await expect(card(page, "query")).toBeVisible();
  await expect(page.getByRole("button", { name: /problem/ })).toBeVisible();

  // Connect it by dragging from the output of activity to its input.
  await page.getByRole("button", { name: "Fit the graph" }).click();
  await page.waitForTimeout(400);
  await card(page, "activity")
    .locator(".react-flow__handle.source")
    .dragTo(card(page, "query").locator(".react-flow__handle.target"));
  await expect(edge(page, "activity.>query")).toHaveCount(1);
  await expect(page.getByRole("button", { name: "Check passed" })).toBeVisible();

  // Delete it with the keyboard, and take that back.
  await card(page, "query").click();
  await page.keyboard.press("Delete");
  await page.getByRole("alertdialog").getByRole("button", { name: "Delete" }).click();
  await expect(card(page, "query")).toHaveCount(0);
  await page.getByRole("button", { name: "Undo" }).click();
  await expect(card(page, "query")).toBeVisible();
  await expect(edge(page, "activity.>query")).toHaveCount(1);

  // Save one commit.
  await page.getByRole("button", { name: "Save" }).click();
  await page.getByLabel("Message").fill("Add a query");
  await page.getByRole("dialog").getByRole("button", { name: "Save" }).click();
  await expect(page.getByRole("dialog")).toHaveCount(0);

  // Build it, and see the result on the card.
  await card(page, "query").click({ button: "right" });
  await page
    .getByRole("menuitem", { name: /^Build/ })
    .first()
    .click();
  const dialog = page.getByRole("dialog");
  await expect(dialog.getByRole("cell", { name: "query", exact: true })).toBeVisible();
  await dialog.getByRole("button", { name: /^Build \d/ }).click();
  await expect(card(page, "query")).toContainText("Built", { timeout: 60_000 });
});

test("the query builder adds steps from a column and shows their rows", async ({ page, request }) => {
  await branch(request, "builder");
  await page.goto(`/projects/${PROJECT}/edit/features?env=builder`);
  await page.getByRole("button", { name: "Steps for n_events" }).click();
  await page.getByRole("menuitem", { name: "Filter rows" }).click();
  const condition = page.getByRole("textbox", { name: "Condition" });
  await condition.fill("n_events > 30");
  await condition.press("Tab");
  await expect(page.getByText("Step 4 ·")).toBeVisible();
  await expect(page.getByText(/^Sample/)).toBeVisible();

  // The text changes by exactly one line.
  await page.getByRole("tab", { name: "YAML" }).click();
  await expect(page.getByText("- join: {with: activity, on: [customer_id], how: left}")).toBeVisible();
  await page.locator(".monaco-editor").hover();
  await page.mouse.wheel(0, 240);
  await expect(page.getByText("- filter: n_events > 30")).toBeVisible();
});

test("the graph and the text stay in step", async ({ page, request }) => {
  await branch(request, "text");
  await open(page, "text");
  await page.getByRole("radio", { name: "YAML" }).click();
  await page.locator(".monaco-editor").first().click();
  await page.keyboard.press("Control+End");
  await page.keyboard.insertText("\n  twice");
  // Half a line is no valid YAML. The graph stays as it was.
  await expect(page.getByText(/Syntax error on line/)).toBeVisible();
  await expect(card(page, "features")).toBeVisible();
  await page.keyboard.type(":");
  for (const line of ["type: query", "input: features", "ops: []"]) {
    await page.keyboard.press("Enter");
    await page.keyboard.insertText(line);
  }
  await expect(card(page, "twice")).toBeVisible();
  await expect(edge(page, "features.>twice")).toHaveCount(1);
});

test("main is read-only and leads to a branch", async ({ page }) => {
  await open(page, "prod");
  await expect(page.getByText("main is read-only")).toBeVisible();
  await expect(page.getByRole("button", { name: "Save" })).toHaveCount(0);
  await page.getByRole("button", { name: "Edit on a branch" }).click();
  await page.getByLabel("Name").fill("from-main");
  await page.getByRole("button", { name: "Create branch" }).click();
  await expect(page).toHaveURL(/env=from-main/);
  await expect(page.getByText("main is read-only")).toHaveCount(0);
});

test("the command bar finds nodes and pages by their words", async ({ page }) => {
  await open(page, "prod");
  await page.keyboard.press("ControlOrMeta+k");
  await page.keyboard.type("feat");
  await expect(page.getByRole("option", { name: /^features_binned/ })).toBeVisible();
  await expect(page.getByRole("option", { name: /Fit the graph/ })).toHaveCount(0);
  await page.keyboard.press("ControlOrMeta+a");
  await page.keyboard.type("trigg");
  await page.keyboard.press("Enter");
  await expect(page).toHaveURL(/\/triggers\?env=prod/);
});
