import { expect, test as setup } from "@playwright/test";

import { post } from "../e2e/project";
import { PROJECT, shot } from "./shot";

setup("sign in", async ({ page }) => {
  await page.goto("/sign-in");
  await expect(page.getByRole("button", { name: "Sign in", exact: true })).toBeVisible();
  await shot(page, "sign-in");
  await page.getByLabel("E-mail").fill(process.env.DATENSTRECKE_ADMIN_EMAIL ?? "");
  await page.getByLabel("Password").fill(process.env.DATENSTRECKE_ADMIN_PASSWORD ?? "");
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Projects" })).toBeVisible();
  await page.context().storageState({ path: "screenshots/.state.json" });

  // The pictures start from a new project. An old one is deleted only when the caller asks for it.
  const known = await page.request.get(`/api/v1/projects/${PROJECT}`);
  if (known.ok()) {
    expect(
      process.env.SCREENSHOTS_REPLACE,
      `The project ${PROJECT} exists. Set SCREENSHOTS_REPLACE=1 to delete it and take the pictures again`,
    ).toBe("1");
    const { status } = await post(page.request, `/projects/${PROJECT}/delete`, { confirm: PROJECT });
    expect(status).toBeLessThan(300);
  }
});
