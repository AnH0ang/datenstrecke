import { test } from "./fixtures";

test("checks", async ({ open, page, shot }) => {
  await open("/checks");
  await shot("checks", page.getByRole("link", { name: "evaluation" }));
});
