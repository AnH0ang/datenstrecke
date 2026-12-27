import { test } from "./fixtures";

// The state "Current" comes from the plan, which arrives after the rest of the page.

test("datasets", async ({ open, page, shot }) => {
  await open("/datasets");
  await shot("datasets", page.getByRole("cell", { name: "Current" }).first());
});

test("dataset", async ({ open, page, shot }) => {
  await open("/datasets/features");
  await shot("dataset-overview", page.getByText("Current", { exact: true }));

  await page.getByRole("tab", { name: "Data" }).click();
  await shot("dataset-data", page.getByRole("cell", { name: "basic" }).first());
});
