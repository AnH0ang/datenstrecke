import { test } from "./fixtures";

test("query builder", async ({ open, page, shot }) => {
  await open("/edit/features");
  await page.getByRole("button", { name: "Add columns" }).click();
  await shot("query-builder", page.getByRole("cell", { name: "customer1@example.com" }));
});
