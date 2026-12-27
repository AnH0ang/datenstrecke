import { test } from "./fixtures";

test("runs", async ({ open, page, shot }) => {
  await open("/runs");
  const runs = page.getByRole("table").getByRole("link");
  await shot("runs", runs.first());

  // The first run ran every step. The step train_churn writes the model.
  await runs.last().click();
  await page.getByRole("button", { name: /^train_churn/ }).click();
  await shot("run-detail", page.getByRole("button", { name: "Log" }));
});

test("run that waits for an approval", async ({ open, page, shot }) => {
  await open("/runs", "prod");
  await page.getByRole("table").getByRole("link").first().click();
  await shot("run-approval", page.getByRole("button", { name: "Approve" }));
});
