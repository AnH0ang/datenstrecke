import { BIKES, expect, test } from "./fixtures";

const TRIGGERS = ["nightly_forecast", "weekly_workshop", "monthly_retrain", "new_reports", "repair_times"];

test("triggers", async ({ open, page, shot }) => {
  await open("/triggers", "prod", BIKES);
  const active = (name: string) => page.getByRole("switch", { name: `${name} is active` });
  for (const name of TRIGGERS) {
    await active(name).click();
    await expect(active(name)).toBeChecked();
  }
  await shot("triggers", page.getByText("When a query on fleet changes"));
  // Nobody wants a build of this project every night.
  for (const name of TRIGGERS) {
    await active(name).click();
    await expect(active(name)).not.toBeChecked();
  }
});
