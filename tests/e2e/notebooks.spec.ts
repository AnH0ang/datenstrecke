import { expect, test } from "@playwright/test";

import { branch, build, PROJECT } from "./project";

test("a notebook runs behind the proxy, reads a dataset, and is stopped", async ({ page, request }) => {
  await branch(request, "notebook");
  await build(request, "notebook", ["features"]);
  await page.goto(`/projects/${PROJECT}/notebooks?env=notebook`);
  await page.getByRole("button", { name: "Open", exact: true }).click();

  // The editor of marimo. Its kernel answers over a WebSocket.
  const editor = page.frameLocator("iframe");
  await expect(editor.getByRole("heading", { name: "Who churns?" })).toBeVisible({ timeout: 60_000 });
  await editor.getByRole("heading", { name: "Who churns?" }).click();
  // Runs every cell. The buttons have no names, and the browser of the tests says that it runs on Windows.
  await page.keyboard.press("Control+Shift+r");
  await expect(editor.getByText("unique: 3").first()).toBeVisible({ timeout: 30_000 });

  await page.getByRole("button", { name: "Stop session" }).click();
  await expect(page.getByRole("button", { name: "Stop session" })).toHaveCount(0);
});
