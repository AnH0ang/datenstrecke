import { ENVIRONMENTS, test } from "./fixtures";

test("notebook", async ({ open, page, shot }) => {
  await open("/notebooks");
  await page.getByRole("button", { name: "Open", exact: true }).click();
  const title = page.frameLocator("iframe").getByRole("heading", { name: "Who churns?" });
  await title.waitFor();
  await page
    .frameLocator("iframe")
    .getByTestId("dir-completion-input")
    .evaluate((field: HTMLInputElement, folder) => {
      field.value = field.value.replace(/^.*(?=\/sessions\/)/, folder);
    }, ENVIRONMENTS);
  await shot("notebook", title);
  await page.getByRole("button", { name: "Stop session" }).click();
});
