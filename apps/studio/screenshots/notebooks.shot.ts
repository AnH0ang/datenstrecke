import { test } from "./fixtures";

test("notebook", async ({ open, page, shot }) => {
  await open("/notebooks");
  await page.getByRole("button", { name: "Open", exact: true }).click();
  await shot("notebook", page.frameLocator("iframe").getByRole("heading", { name: "Who churns?" }));
  await page.getByRole("button", { name: "Stop session" }).click();
});
