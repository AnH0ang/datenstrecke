import type { Locator, Page } from "@playwright/test";

import { BRANCH, expect, PROJECT, test } from "./fixtures";

// The pictures of the start page, docs/index.html. It shows them next to text, so they come from smaller windows than
// those of the documentation, or hold one part of a page.

/** The flow that trains the model, coloured by the kind of each dataset. */
const FLOW = `flow=${encodeURIComponent("flows/model.yaml")}&color=kind`;

/** Writes docs/images/<name>.png with one part of the page. */
async function part(page: Page, name: string, locator: Locator) {
  await expect(locator).toBeVisible();
  await expect(page.locator("[aria-busy=true]")).toHaveCount(0);
  await expect(locator).toHaveScreenshot(`${name}.png`);
}

/** The card that holds this text. */
const card = (page: Page, text: string | RegExp) =>
  page.locator("[data-slot=card]").filter({ has: page.getByText(text, { exact: true }) });

/** Opens the flow without the inspector, and waits until its cards know their state. */
async function openFlow(page: Page, down: boolean) {
  await page.addInitScript((value) => {
    localStorage.setItem("flow-direction-down", value);
    localStorage.setItem("inspector", "false");
  }, String(down));
  await page.goto(`/projects/${PROJECT}?env=${BRANCH}&${FLOW}`);
  await expect(page.locator(".react-flow__node[data-id=churn_model] [data-status=success]")).toBeVisible();
}

test("flow", async ({ page, shot }) => {
  await page.setViewportSize({ width: 1440, height: 660 });
  await openFlow(page, false);
  await shot("home-flow", page.getByRole("button", { name: "Check passed" }));
});

test("flow on a phone", async ({ page }) => {
  await page.setViewportSize({ width: 480, height: 800 });
  await openFlow(page, true);
  await part(page, "home-flow-narrow", page.locator(".react-flow"));
});

test("query", async ({ open, page, shot }) => {
  await page.setViewportSize({ width: 1000, height: 720 });
  await open("/edit/join_features");
  await page.getByRole("button", { name: "Add columns" }).click();
  await shot("home-query", page.getByRole("cell", { name: "customer1@example.com" }));
});

test("model", async ({ open, page }) => {
  await page.setViewportSize({ width: 1040, height: 1000 });
  await open("/models/churn_model");
  await page.getByRole("tab", { name: "Evaluation" }).click();
  await part(page, "home-model", page.getByRole("main"));
});

test("changes", async ({ open, page, shot }) => {
  await page.setViewportSize({ width: 1200, height: 860 });
  await open("/changes");
  await shot("home-changes", page.getByText("Check passed"));
});

test("changes on a phone", async ({ open, page, shot }) => {
  await page.setViewportSize({ width: 480, height: 850 });
  await open("/changes");
  await shot("home-changes-narrow", page.getByText("Check passed"));
});

// In a window this narrow, the sidebar makes way and a card fills the width.
test.describe("cards", () => {
  test.use({ viewport: { width: 640, height: 900 } });

  test("approval", async ({ open, page }) => {
    await open("/runs", "prod");
    await page.getByRole("table").getByRole("link").first().click();
    await part(page, "home-approval", card(page, "churn_scores waits for an approval"));
  });

  test("steps", async ({ open, page }) => {
    await open("/runs");
    // The first run ran every step.
    const runs = page.getByRole("table").getByRole("link");
    await runs.first().waitFor();
    await runs.last().click();
    await page.mouse.move(0, 0);
    await part(page, "home-steps", card(page, "Steps"));
  });

  test("triggers", async ({ open, page }) => {
    await page.setViewportSize({ width: 1140, height: 900 });
    await open("/triggers", "prod");
    await part(page, "home-triggers", page.locator("[data-slot=card]"));
  });
});

test("checks", async ({ page }) => {
  await page.setViewportSize({ width: 1200, height: 660 });
  await page.goto(`/projects/${PROJECT}?env=${BRANCH}&node=features&tab=checks`);
  const inspector = page.getByRole("complementary", { name: "Inspector" });
  await expect(inspector.getByText(/^Built/)).toBeVisible();
  await part(page, "home-checks", inspector);
});
