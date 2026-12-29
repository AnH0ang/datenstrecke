import { test } from "./fixtures";

test("query builder", async ({ open, page, shot }) => {
  // The transform that writes the dataset features.
  await open("/edit/join_features");
  await page.getByRole("button", { name: "Add columns" }).click();
  await page.getByRole("gridcell", { name: "customer1@example.com" }).waitFor();
  // The summaries come after the rows.
  await shot("query-builder", page.getByText("5 distinct", { exact: true }));
});
