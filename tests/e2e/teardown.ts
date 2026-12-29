import { expect, test as teardown } from "@playwright/test";

import { PROJECT, send } from "./project";

teardown("delete the project", async ({ page }) => {
  const { status } = await send(page.request, "DELETE", `/projects/${PROJECT}`, { confirm: PROJECT });
  expect(status).toBeLessThan(300);
});
