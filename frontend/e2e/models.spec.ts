import { expect, test } from "@playwright/test";

import { branch, build, PROJECT } from "./project";

const P = `/projects/${PROJECT}`;

test("a trained model can be judged, questioned and written about", async ({ page, request }) => {
  // It trains a model first, and each question loads that model on a worker.
  test.setTimeout(400_000);
  const slow = { timeout: 90_000 };
  await branch(request, "models");
  await build(request, "models", ["evaluation"]);

  await page.goto(`${P}/models/churn_model?env=models`);
  const tab = (name: string) => page.getByRole("tab", { name, exact: true }).click();

  // A note and its tags show up in the list of versions.
  await page.getByRole("button", { name: "Add", exact: true }).click();
  await page.getByLabel("Note").fill("The first one");
  await page.getByLabel("Tags").fill("candidate, spring");
  await page.getByRole("button", { name: "Save", exact: true }).click();
  await expect(page.getByRole("row", { name: /candidate/ })).toBeVisible();

  // The slider changes the errors, and a cell shows its rows with their reasons.
  await tab("Evaluation");
  const slider = page.getByRole("slider", { name: "Threshold" });
  await expect(slider).toHaveAttribute("aria-valuetext", "0.5");
  const missed = page.getByRole("button", { name: /rows are True and predicted False/ });
  const before = await missed.textContent();
  await slider.press("End");
  await expect(missed).not.toHaveText(before ?? "");
  await page.getByRole("button", { name: "Best f1" }).click();
  await missed.click();
  const sheet = page.getByRole("dialog");
  await expect(sheet.getByText("What moved this prediction the most")).toBeVisible(slow);

  // One of these rows goes into the form, where the smallest change that flips it can be searched.
  await sheet.getByRole("button", { name: "What if it were different?" }).click();
  await expect(page.getByText("The row that you picked.")).toBeVisible();
  await page.getByRole("button", { name: "Predict" }).click();
  await expect(page.getByText("The model says")).toBeVisible(slow);
  await page.getByRole("button", { name: "Search", exact: true }).click();
  await page.getByRole("button", { name: "Try it" }).first().click(slow);
  await expect(page.getByText("What would change it?")).toBeVisible(slow);

  await tab("Explanations");
  await expect(page.getByText("Permutation importance")).toBeVisible();
  await expect(page.getByText("Partial dependence")).toBeVisible();
  await tab("Trees");
  await expect(page.getByRole("region", { name: "Tree" }).getByText("All rows")).toBeVisible(slow);
  await tab("Card");
  await page.getByLabel("Purpose").fill("Whom to call this week");
  await page.getByRole("button", { name: "Save", exact: true }).click();
  const paper = page.frameLocator('iframe[title^="Model card"]');
  await expect(paper.getByText("Whom to call this week")).toBeVisible();
  await expect(paper.getByText("The first one")).toBeVisible();
  await expect(paper.getByText("ROC curve")).toBeVisible();
});

test("a chosen threshold goes into the flow", async ({ page, request }) => {
  test.setTimeout(300_000);
  await branch(request, "cutoff");
  await build(request, "cutoff", ["evaluation"]);
  await page.goto(`${P}/models/churn_model?env=cutoff`);
  await page.getByRole("tab", { name: "Evaluation" }).click();
  await page.getByRole("slider", { name: "Threshold" }).press("ArrowLeft");
  await page.getByRole("button", { name: "Use in the flow" }).click();
  await expect(page.getByText(/Threshold 0\.49 is set in/)).toBeVisible();
  await expect(page.getByRole("textbox", { name: "Threshold" })).toHaveValue("0.49");
});
