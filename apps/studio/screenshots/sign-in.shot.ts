import { test } from "./fixtures";

test.use({ storageState: { cookies: [], origins: [] } });

test("sign in", async ({ page, shot }) => {
  await page.goto("/sign-in");
  await shot("sign-in", page.getByRole("button", { name: "Sign in", exact: true }));
});
