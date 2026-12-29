import { test } from "./fixtures";

test("roles", async ({ page, shot }) => {
  await page.goto("/roles");
  await shot("roles", page.getByText("Sees everything but rows and secrets"));
});
