import { build, edit } from "./api";
import { expect, SAMPLE, test } from "./fixtures";

test("a failed run names the broken step, and goes on from there once it is fixed", async ({
  page,
  request,
  branch,
}) => {
  const at = { project: SAMPLE, branch, path: "flows/features.yaml" };
  const [works, breaks] = ["COUNT(*) AS customers", "SUM(CAST(plan AS INTEGER)) AS customers"];
  // The check knows columns and types, but not that the text is no number.
  await edit(request, { ...at, before: works, after: breaks });
  const run = await build(request, SAMPLE, branch, ["churn_by_plan"]);

  await page.goto(`/projects/${SAMPLE}/runs/${run.id}?env=${branch}`);
  await expect(page.getByText("rate_by_plan failed")).toBeVisible();
  await expect(page.getByRole("alert").filter({ hasText: "conversion from `str`" })).toBeVisible();

  await edit(request, { ...at, before: breaks, after: works });
  await page.getByRole("button", { name: "Build again" }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Build 1 step" }).click();
  await page.getByRole("button", { name: "Open run" }).click();
  await expect(page.getByText("Succeeded")).toBeVisible({ timeout: 60_000 });
});
