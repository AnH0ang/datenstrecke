import { test } from "./fixtures";

test("pools", async ({ page, shot }) => {
  await page.goto("/pools");
  await shot("pools", page.getByText("Online").first());
});
