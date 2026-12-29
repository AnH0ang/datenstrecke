import { PROJECT, test } from "./fixtures";

test("new token", async ({ page, shot }) => {
  await page.goto("/account");
  await page.getByRole("button", { name: "New token" }).click();
  await page.getByRole("dialog").getByRole("combobox").first().click();
  await page.getByRole("option", { name: PROJECT }).click();
  await page.getByLabel("Name").fill("laptop");
  // The token does not exist yet, so the picture shows no secret.
  await shot("token-new", page.getByRole("checkbox", { name: "flow:read" }));
});
