import { edit, post } from "./api";
import { expect, test } from "./fixtures";

test("a change is published to prod, built there and approved", async ({ page, request, project }) => {
  await post(request, `/projects/${project}/branches/create`, { name: "gate", start: "main" });
  await edit(request, {
    project,
    branch: "gate",
    path: "flows/features.yaml",
    before: "  features:\n    checks:\n",
    after: "  churn_by_plan:\n    checks:\n      - approval: prod\n\n  features:\n    checks:\n",
  });

  await page.goto(`/projects/${project}/changes?env=gate`);
  await expect(page.getByText("1 commit ahead")).toBeVisible();
  await expect(page.getByText("Check passed")).toBeVisible();
  // The title is saved when the field loses the focus.
  const saved = page.waitForResponse(/\/merge-request$/);
  await page.getByLabel("Title").fill("Ask before a new report");
  await page.getByLabel("Title").blur();
  await saved;
  await page.getByRole("button", { name: "Publish to prod" }).click();
  await page.getByRole("alertdialog").getByRole("button", { name: "Publish" }).click();

  // Publishing leads to the run. The report waits for a person, and the rest of the run goes on without it.
  await expect(page.getByText("Waiting for approval")).toBeVisible({ timeout: 90_000 });
  const run = page.url();
  await page.goto("/inbox");
  const card = page.locator("[data-slot=card]").filter({ hasText: project });
  await card.getByLabel("Comment").fill("Looks right");
  await card.getByRole("button", { name: "Approve" }).click();
  await expect(card).toHaveCount(0);

  await page.goto(run);
  await expect(page.getByText(/^approved by .*“Looks right”$/)).toBeVisible();
  await expect(page.getByRole("button", { name: /^rate_by_plan .* built/ })).toBeVisible();
  await page.goto(`/projects/${project}/datasets/churn_by_plan?env=prod`);
  await expect(page.getByText("Current", { exact: true })).toBeVisible();
  await page.goto(`/projects/${project}/changes?env=prod`);
  await expect(page.getByText("Ask before a new report")).toBeVisible();
});
