import { expect, test as setup } from "@playwright/test";

import { post, PROJECT, send } from "./project";

setup("sign in and create a project", async ({ page }) => {
  await page.goto("/sign-in");
  await page.getByLabel("E-mail").fill(process.env.DATENSTRECKE_ADMIN_EMAIL ?? "");
  await page.getByLabel("Password").fill(process.env.DATENSTRECKE_ADMIN_PASSWORD ?? "");
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Projects" })).toBeVisible();
  // Left over from a run that was stopped.
  await send(page.request, "DELETE", `/projects/${PROJECT}`, { confirm: PROJECT });
  const { status, body } = await post(page.request, "/projects", { slug: PROJECT, template: "churn" });
  expect(status, JSON.stringify(body)).toBeLessThan(300);
  // The first check of a new lockfile installs its Python environment. No test should wait for that.
  setup.setTimeout(240_000);
  const checked = await post(page.request, `/projects/${PROJECT}/checks`, {}, { env: "prod" });
  expect(checked.status, JSON.stringify(checked.body)).toBe(200);
  await page.context().storageState({ path: "tests/e2e/.state.json" });
});
