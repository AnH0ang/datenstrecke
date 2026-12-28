import { BIKES, BRANCH, test } from "./fixtures";

test("report", async ({ open, page, shot }) => {
  await open("/reports/demand", "prod", BIKES);
  await shot("report", page.getByText("Trips by the week, in each district"));
});

test("edit a report", async ({ open, page, shot }) => {
  await open("/reports/demand", BRANCH, BIKES);
  await page.getByRole("button", { name: "Edit" }).click();
  await shot("report-edit", page.getByRole("button", { name: "Add a text" }));
});
