import { test } from "./fixtures";

test("inbox", async ({ page, shot }) => {
  await page.goto("/inbox");
  await shot("inbox", page.getByRole("button", { name: "Approve" }));
});
