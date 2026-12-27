import { expect, test as teardown } from "@playwright/test";

import { post, PROJECT } from "./project";

teardown("delete the project", async ({ page }) => {
  const { status } = await post(page.request, `/projects/${PROJECT}/delete`, { confirm: PROJECT });
  expect(status).toBeLessThan(300);
});
