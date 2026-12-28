import { ENVIRONMENTS, test } from "./fixtures";

test("runs", async ({ open, page, shot }) => {
  // A warning in the log names the file that it is from.
  await page.route("**/runs/*/logs?*", async (route) => {
    const answer = await route.fetch();
    const body = (await answer.text()).replaceAll(/\/[^\s"]+(?=\/[0-9a-f]+\/lib\/python)/g, ENVIRONMENTS);
    await route.fulfill({ response: answer, body });
  });
  await open("/runs");
  const runs = page.getByRole("table").getByRole("link");
  await shot("runs", runs.first());

  // The first run ran every step. The step train_churn writes the model.
  await runs.last().click();
  await page.getByRole("button", { name: /^train_churn/ }).click();
  await shot("run-detail", page.getByRole("button", { name: "Log" }));
});

test("run that waits for an approval", async ({ open, page, shot }) => {
  await open("/runs", "prod");
  await page.getByRole("table").getByRole("link").first().click();
  await shot("run-approval", page.getByRole("button", { name: "Approve" }));
});
