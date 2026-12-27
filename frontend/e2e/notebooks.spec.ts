import { build } from "./api";
import { expect, SAMPLE, test } from "./fixtures";

test("a notebook opens inside the Studio, runs and stops", async ({ page, request, branch }) => {
  await build(request, SAMPLE, branch, ["features"]);
  await page.goto(`/projects/${SAMPLE}/notebooks?env=${branch}`);
  await page.getByRole("button", { name: "Open", exact: true }).click();
  // It comes from a worker, through the proxy, which asks the server who may see it.
  const notebook = page.frameLocator("iframe");
  await expect(notebook.getByRole("heading", { name: "Who churns?" })).toBeVisible();
  await expect(notebook.getByText("churn_rate").first()).toBeVisible();
  await page.getByRole("button", { name: "Stop session" }).click();
  await expect(page.getByText("The session has stopped")).toBeVisible();
});
