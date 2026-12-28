import { BIKES, PROJECT, test } from "./fixtures";

test("projects", async ({ page, shot }) => {
  await page.goto("/");
  await shot("projects", page.getByRole("link", { name: PROJECT }));
});

test("overview of a project", async ({ open, page, shot }) => {
  await open("/overview", "prod", BIKES);
  await shot("project-overview", page.getByRole("heading", { name: "Bike share", exact: true }));
});

test("new project", async ({ page, shot }) => {
  await page.goto("/");
  await page.getByRole("button", { name: "New project" }).click();
  await page.getByRole("radio", { name: /^Example/ }).click();
  await page.getByLabel("Key").fill(PROJECT);
  await page.getByLabel("Description").fill("Weekly churn scores for the retention team.");
  await shot("new-project", page.getByRole("button", { name: "Create project" }));
});
