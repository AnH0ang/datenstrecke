import { test } from "./fixtures";

test("search in all projects", async ({ open, page, shot }) => {
  await open("/runs");
  await page.getByRole("table").waitFor();
  await page.keyboard.press("ControlOrMeta+k");
  await page.keyboard.type("trips");
  await shot("search-projects", page.getByRole("option", { name: /^trips Certified/ }));
});
