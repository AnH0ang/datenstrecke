import { expect, SAMPLE, test } from "./fixtures";

// What the build of the setup has left behind in prod. The demo data is the same each time, so its counts are known.
const P = `/projects/${SAMPLE}`;

test("the run lists its steps with their checks and logs", async ({ page }) => {
  await page.goto(`${P}/runs?env=prod`);
  await page
    .getByRole("row", { name: /Succeeded/ })
    .getByRole("link")
    .first()
    .click();
  await expect(page.getByText(/^Finished after/)).toBeVisible();

  await page.getByRole("button", { name: /^join_features/ }).click();
  await expect(page.getByText(/^unique: /)).toBeVisible();
  await page.getByRole("button", { name: /^train_churn/ }).click();
  await expect(page.getByLabel("Log of train_churn")).not.toBeEmpty();
});

test("a dataset shows its state, its schema and its rows", async ({ page }) => {
  await page.goto(`${P}/datasets?env=prod`);
  const row = page.getByRole("row", { name: /^features features/ });
  await expect(row).toContainText("Current");
  await expect(row).toContainText("Passed");
  await expect(row).toContainText("5,000");

  await row.getByRole("link", { name: "features", exact: true }).click();
  await expect(page.getByText("come from all 5,000 rows")).toBeVisible();
  await page.getByRole("tab", { name: "Data" }).click();
  await expect(page.getByText(/the built snapshot has 5,000 rows/)).toBeVisible();
  await expect(page.getByRole("cell", { name: "basic" }).first()).toBeVisible();
});

test("a model shows its version and how good it is", async ({ page }) => {
  await page.goto(`${P}/models/churn_model?env=prod`);
  await expect(page.getByText("prod: version 1")).toBeVisible();
  await page.getByRole("tab", { name: "Evaluation" }).click();
  await expect(page.getByText("ROC curve")).toBeVisible();
});
