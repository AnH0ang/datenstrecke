import { test } from "./fixtures";

test("changes", async ({ open, page, shot }) => {
  await open("/changes");
  await shot("changes", page.getByText("Check passed"));
});
