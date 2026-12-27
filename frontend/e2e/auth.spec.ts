import type { Page } from "@playwright/test";

import { ADMIN, VIEWER_STATE } from "./accounts";
import { send } from "./api";
import { expect, SAMPLE, test } from "./fixtures";

const RUNS = `/projects/${SAMPLE}/runs?env=prod`;

async function signIn(page: Page, password: string) {
  await page.getByLabel("E-mail").fill(ADMIN.email);
  await page.getByLabel("Password").fill(password);
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
}

test.describe("signed out", () => {
  test.use({ storageState: { cookies: [], origins: [] } });

  test("the sign-in refuses a wrong password, leads back to the page, and ends with the sign-out", async ({ page }) => {
    await page.goto(RUNS);
    await signIn(page, "wrong");
    await expect(page.getByText("The e-mail address or the password is wrong")).toBeVisible();

    await signIn(page, ADMIN.password);
    await expect(page.getByRole("heading", { level: 1, name: "Runs" })).toBeVisible();

    await page.getByRole("button", { name: ADMIN.email }).click();
    await page.getByRole("menuitem", { name: "Sign out" }).click();
    await expect(page.getByRole("button", { name: "Sign in", exact: true })).toBeVisible();
    await page.goto(RUNS);
    await expect(page).toHaveURL(/\/sign-in/);
  });

  test("the proxy keeps MLflow and Temporal closed", async ({ request }) => {
    for (const path of ["/mlflow/", "/temporal/"]) expect((await request.get(path)).status(), path).toBe(401);
  });
});

test("the proxy opens MLflow and Temporal for an administrator", async ({ request }) => {
  for (const path of ["/mlflow/", "/temporal/"]) await expect(await request.get(path), path).toBeOK();
});

test.describe("as a viewer", () => {
  test.use({ storageState: VIEWER_STATE });

  test("results are there to see, but no rows, and nothing can be built", async ({ page, request }) => {
    await page.goto(`/projects/${SAMPLE}/datasets/features?env=prod`);
    await expect(page.getByRole("cell", { name: "tenure_days", exact: true })).toBeVisible();
    await page.getByRole("tab", { name: "Data" }).click();
    await expect(page.getByRole("alert")).toHaveText("Missing scope dataset:preview");

    await page.getByRole("button", { name: "Build", exact: true }).click();
    const plan = page.getByRole("dialog");
    await expect(plan.getByText("Nothing runs until you start the build")).toBeVisible();
    await plan.getByRole("button", { name: /^(Build|Everything is current)/ }).hover({ force: true });
    await expect(page.getByRole("tooltip")).toHaveText("Missing scope flow:run");

    // The Studio only explains. The server is what refuses.
    const answer = await send(request, `/projects/${SAMPLE}/build`, {}, { env: "prod" });
    expect(answer.status()).toBe(403);
  });
});
