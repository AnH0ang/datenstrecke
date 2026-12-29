import { expect, test } from "./fixtures";

test("changes", async ({ open, page, shot }) => {
  await open("/changes");
  // The editor that shows the diff loads after the page.
  await expect(page.locator(".monaco-diff-editor .line-insert").first()).toBeVisible();
  await shot("changes", page.getByText("Check passed"));
});
