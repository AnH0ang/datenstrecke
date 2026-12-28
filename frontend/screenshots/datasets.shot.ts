import { expect, resize, test } from "./fixtures";

// The state "Current" comes from the plan, which arrives after the rest of the page.

test("datasets", async ({ open, page, shot }) => {
  await open("/datasets");
  await shot("datasets", page.getByRole("cell", { name: "Current" }).first());
});

test("dataset", async ({ open, page, shot }) => {
  await open("/datasets/features");
  await shot("dataset-overview", page.getByText("Current", { exact: true }));

  await page.getByRole("button", { name: "spend", exact: true }).click();
  await shot("dataset-profile", page.getByText("Standard deviation"));
  await page.keyboard.press("Escape");

  await page.getByRole("tab", { name: "Data" }).click();
  await expect(page.getByRole("cell", { name: "basic" }).first()).toBeVisible();
  await page.getByRole("button", { name: "Add a filter" }).click();
  await page.getByRole("combobox").filter({ hasText: "customer_id" }).click();
  await page.getByRole("option", { name: /^spend/ }).click();
  await page.getByLabel("Comparison").click();
  await page.getByRole("option", { name: "more than" }).click();
  await page.getByLabel("Value").fill("500");
  await page.getByRole("button", { name: "Apply" }).click();
  await shot("dataset-data", page.getByText(/that fit the filter$/));
});

test("dataset charts", async ({ open, page, shot }) => {
  await open("/datasets/features");
  await expect(page.getByText("Current", { exact: true })).toBeVisible();
  await page.getByRole("tab", { name: "Charts" }).click();
  await page.getByRole("radio", { name: "Bars" }).click();
  await page.getByLabel("Axis", { exact: true }).click();
  await page.getByRole("option", { name: /^country/ }).click();
  await page.getByLabel("Show", { exact: true }).click();
  await page.getByRole("option", { name: "Mean" }).click();
  await page.getByLabel("Of", { exact: true }).click();
  await page.getByRole("option", { name: /^spend/ }).click();
  await page.getByLabel("Color", { exact: true }).click();
  await page.getByRole("option", { name: /^plan/ }).click();
  await shot("dataset-charts", page.getByText("Mean of spend for each country, by plan"));
});

test("dataset correlations", async ({ open, page, shot }) => {
  await open("/datasets/features");
  await expect(page.getByText("Current", { exact: true })).toBeVisible();
  await page.getByRole("tab", { name: "Correlations" }).click();
  await expect(page.getByRole("button", { name: "Chart of plan" })).toBeVisible();
  await shot("dataset-correlations", page.getByRole("button", { name: /^plan and spend/ }));
});

test("lineage of a column", async ({ open, page, shot }) => {
  await open("/datasets/activity");
  await expect(page.getByText("Current", { exact: true })).toBeVisible();
  await page.getByRole("tab", { name: "Lineage" }).click();
  await page.getByLabel("Column to follow").click();
  await page.getByRole("option", { name: /^spend/ }).click();
  // Tall enough for the lists below the graph.
  await resize(page, 1020);
  await shot("column-lineage", page.getByText("Comes from"));
});

test("query", async ({ open, page, shot }) => {
  await open("/query");
  await page.getByRole("button", { name: "Columns of features", exact: true }).click();
  // The types come with the check.
  await expect(page.getByText("Boolean", { exact: true })).toBeVisible();
  await page.locator(".monaco-editor").first().click();
  await page.keyboard.insertText(
    "SELECT f.country, f.plan, COUNT(*) AS customers, AVG(s.probability) AS risk\nFROM features f\nJOIN churn_scores s ON s.customer_id = f.customer_id\nGROUP BY f.country, f.plan\nORDER BY risk DESC",
  );
  await page.keyboard.press("ControlOrMeta+Enter");
  // The cursor of the editor blinks until something else is clicked.
  await page.getByText("15 rows").click();
  await shot("query", page.getByText("15 rows"));
});
