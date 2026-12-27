import { test } from "./fixtures";

test("query builder", async ({ open, page, shot }) => {
  // The transform that writes the data node features.
  await open("/edit/join_features");
  await page.getByRole("button", { name: "Add columns" }).click();
  await shot("query-builder", page.getByRole("cell", { name: "customer1@example.com" }));
});
