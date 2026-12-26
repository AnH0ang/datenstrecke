import { test } from "./fixtures";

test("files", async ({ open, page, shot }) => {
  await open("/files");
  await page.getByRole("navigation", { name: "Files" }).getByRole("button", { name: "features.yaml" }).first().click();
  await shot("files", page.locator(".monaco-editor").getByText("customers").first());
});
