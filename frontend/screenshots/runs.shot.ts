import { test } from "./fixtures";

test("runs", async ({ open, page, shot }) => {
  await open("/runs");
  const runs = page.getByRole("table").getByRole("link");
  await shot("runs", runs.first());

  // The first run built every node.
  await runs.last().click();
  await page.getByRole("button", { name: "churn_model" }).click();
  await shot("run-detail", page.getByRole("button", { name: "Log" }));
});

test("run that waits for an approval", async ({ open, page, shot }) => {
  await open("/runs", "prod");
  await page.getByRole("table").getByRole("link").first().click();
  await shot("run-approval", page.getByRole("button", { name: "Approve" }));
});
