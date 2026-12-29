import { test } from "./fixtures";

test("triggers", async ({ open, page, shot }) => {
  await open("/triggers", "prod");
  await shot("triggers", page.getByRole("switch", { name: "weekly_scores is active" }));
});
