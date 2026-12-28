import { test } from "./fixtures";

test("triggers", async ({ open, page, shot }) => {
  await open("/triggers", "prod");
  for (const name of ["weekly_scores", "monthly_retrain"]) {
    await page.getByRole("switch", { name: `${name} is active` }).check();
  }
  await shot("triggers", page.getByRole("switch", { name: "weekly_scores is active" }));
});
