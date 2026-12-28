import { test } from "./fixtures";

test("appearance", async ({ page, shot }) => {
  await page.goto("/appearance");
  await shot("appearance", page.getByRole("radio", { name: "High contrast" }));
});
