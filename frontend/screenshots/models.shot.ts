import { test } from "./fixtures";

test("model", async ({ open, page, shot }) => {
  await open("/models/churn_model");
  await shot("model-versions", page.getByText("What it was trained from"));

  await page.getByRole("tab", { name: "Evaluation" }).click();
  await shot("model-evaluation", page.getByText("ROC curve"));
});
