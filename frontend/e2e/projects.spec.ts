import { expect, test, unique } from "./fixtures";

test("a new project starts from the example, on a branch where work can begin", async ({ page }) => {
  const key = unique("new");
  await page.goto("/");
  await page.getByRole("button", { name: "New project" }).click();
  await page.getByRole("radio", { name: /^Example/ }).click();
  await page.getByLabel("Key").fill(key);
  await page.getByLabel("Description").fill("Made by a test");
  await page.getByRole("button", { name: "Create project" }).click();

  await expect(page).toHaveURL(new RegExp(`/projects/${key}\\?env=first-steps`));
  // The first check of a project installs its Python environment.
  await expect(page.getByRole("button", { name: "Check passed" })).toBeVisible({ timeout: 60_000 });

  await page.goto("/");
  await page.getByLabel("Search projects").fill(key);
  await expect(page.getByRole("link", { name: key })).toBeVisible();
  await expect(page.getByText("No runs yet")).toHaveCount(1);
});
