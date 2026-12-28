import { expect, test, UNBUILT } from "./fixtures";

test("changes", async ({ open, page, shot }) => {
  await open("/changes");
  // The editor that shows the diff loads after the page.
  await expect(page.locator(".monaco-diff-editor .line-insert").first()).toBeVisible();
  await shot("changes", page.getByText("Check passed"));
});

test("comparison of a dataset with prod", async ({ open, page, shot }) => {
  await open("/changes");
  await page.getByRole("button", { name: "features", exact: true }).click();
  const sheet = page.getByRole("dialog");
  await expect(sheet.getByText(/^1 to 100 of/)).toBeVisible();
  await shot("data-comparison", sheet.getByRole("button", { name: /^Changed/ }));
});

test("review by a second person", async ({ open, page, shot }) => {
  await open("/changes", "spend-per-visit", UNBUILT);
  await expect(page.locator(".monaco-diff-editor .line-insert").first()).toBeVisible();
  await page.getByLabel("Comment").fill("The first visit counts as one. Looks right.");
  await expect(page.getByText("Check passed")).toBeVisible();
  await shot("branch-review", page.getByRole("button", { name: "Approve" }));
});
