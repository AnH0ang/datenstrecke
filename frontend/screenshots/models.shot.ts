import { test } from "./fixtures";

test("model", async ({ open, page, shot }) => {
  await open("/models/churn_model");
  await shot("model-versions", page.getByText("What it was trained from"));

  await page.getByRole("tab", { name: "Evaluation" }).click();
  await shot("model-evaluation", page.getByText("ROC curve"));
});

test("training", async ({ open, page, shot }) => {
  // The example trains a single estimator. This is the answer for a train_auto transform on the same rows.
  await page.route("**/models/churn_model/training?*", (route) => route.fulfill({ path: "screenshots/training.json" }));
  // Tall enough for the leaderboard and the plots below it.
  await page.setViewportSize({ width: 1280, height: 1345 });
  await open("/models/churn_model");
  await page.getByRole("tab", { name: "Training" }).click();
  await shot("model-training", page.getByText("Where the best trials lie"));
});
