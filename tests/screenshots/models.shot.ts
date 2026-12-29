import { expect, test } from "./fixtures";

const slow = { timeout: 90_000 };

test("versions, evaluation and explanations", async ({ open, page, shot }) => {
  await open("/models/churn_model");
  await shot("model-versions", page.getByText("What it was trained from"));

  await page.getByRole("tab", { name: "Evaluation" }).click();
  await page.getByRole("button", { name: "Best f1" }).click();
  // The metrics above it are in the picture of the versions, and the matrix below it is not.
  await page
    .getByText("From this probability on")
    .evaluate((hint) => hint.closest("[data-slot=card]")?.scrollIntoView());
  await page.mouse.move(0, 0);
  await shot("model-evaluation", page.getByText("Confusion matrix"));

  await page.getByRole("tab", { name: "Explanations" }).click();
  await shot("model-explanations", page.getByText("Permutation importance"));
});

test("what if", async ({ open, page, shot }) => {
  await open("/models/churn_model");
  await page.getByRole("tab", { name: "What if" }).click();
  await page.getByRole("button", { name: "Predict" }).click();
  await expect(page.getByText("The model says")).toBeVisible(slow);
  await shot("model-what-if", page.getByText("What would change it?"));
});

test("compare", async ({ open, page, shot }) => {
  await open("/models/churn_model");
  const boxes = page.getByRole("checkbox", { name: /Compare version/ });
  await expect(boxes).toHaveCount(2);
  for (const box of await boxes.all()) await box.check();
  await page.getByRole("tab", { name: "Compare" }).click();
  await page
    .getByText("ROC curve")
    .evaluate((title) => title.closest("[data-slot=card]")?.scrollIntoView({ block: "end" }));
  await page.mouse.move(0, 0);
  await shot("model-compare", page.getByText("ROC curve"));
});

test("training", async ({ open, page, shot }) => {
  // The example trains a single estimator. This is the answer for a train_auto transform on the same rows.
  await page.route("**/models/churn_model/training?*", (route) =>
    route.fulfill({ path: "tests/screenshots/training.json" }),
  );
  // Tall enough for the leaderboard and the plots below it.
  await page.setViewportSize({ width: 1280, height: 1345 });
  await open("/models/churn_model");
  await page.getByRole("tab", { name: "Training" }).click();
  await shot("model-training", page.getByText("Where the best trials lie"));
});
