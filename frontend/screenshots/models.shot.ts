import { BIKES, expect, resize, test, UNBUILT } from "./fixtures";

const slow = { timeout: 90_000 };
const weeksBefore = (time: string, weeks: number) => new Date(Date.parse(time) - weeks * 7 * 86_400_000).toISOString();

test("versions, evaluation and explanations", async ({ open, page, shot }) => {
  await open("/models/churn_model");
  await shot("model-versions", page.getByText("What it was trained from"));

  await page.getByRole("tab", { name: "Evaluation" }).click();
  await page.getByRole("button", { name: "Best f1" }).click();
  // The metrics above it are in the picture of the versions, and the matrix below it is not.
  await page
    .getByText("From this probability on")
    .evaluate((hint) => hint.closest("[data-slot=card]")?.scrollIntoView());
  await shot("model-evaluation", page.getByText("Confusion matrix"));

  await page.getByRole("tab", { name: "Explanations" }).click();
  await shot("model-explanations", page.getByText("Permutation importance"));
});

test("what if", async ({ open, page, shot }) => {
  await open("/models/churn_model");
  await page.getByRole("tab", { name: "What if" }).click();
  await page.getByRole("button", { name: "Predict" }).click();
  await expect(page.getByText("The model says")).toBeVisible(slow);
  await page.getByRole("tab", { name: "What if" }).evaluate((tab) => tab.scrollIntoView());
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
  await shot("model-compare", page.getByText("ROC curve"));
});

test("training", async ({ open, page, shot }) => {
  // The example trains a single estimator. This is the answer for a train_auto transform on the same rows.
  await page.route("**/models/churn_model/training?*", (route) => route.fulfill({ path: "screenshots/training.json" }));
  await open("/models/churn_model");
  // Tall enough for the leaderboard and the plots below it.
  await resize(page, 1345);
  await page.getByRole("tab", { name: "Training" }).click();
  await shot("model-training", page.getByText("Where the best trials lie"));
});

test("drift", async ({ open, page, shot }) => {
  await open("/models/churn_model", "next-weeks", UNBUILT);
  await page.getByRole("tab", { name: "Drift" }).click();
  await page.getByRole("button", { name: /^days_since_seen/ }).click();
  // Tall enough for the four parts of the page.
  await resize(page, 1660);
  await shot("model-drift", page.getByText("Over the last builds").first());
});

test("quality over time", async ({ open, page, shot }) => {
  // The setup makes the forecasts of six weeks within a minute. Here each build is at the day that it was made for.
  await page.route("**/models/demand_model/quality?*", async (route) => {
    const answer = await route.fetch();
    const { evaluations } = (await answer.json()) as { evaluations: { builds: { built_at: string }[] }[] };
    for (const { builds } of evaluations) {
      for (const [index, build] of builds.toReversed().entries()) {
        build.built_at = weeksBefore(build.built_at, index);
      }
    }
    await route.fulfill({ response: answer, json: { evaluations } });
  });
  // The first of them trained the model.
  await page.route("**/models/demand_model?*", async (route) => {
    const answer = await route.fetch();
    const body = (await answer.text()).replaceAll(
      /"built_at":"([^"]+)"/g,
      (_, time: string) => `"built_at":"${weeksBefore(time, 5)}"`,
    );
    await route.fulfill({ response: answer, body });
  });
  await open("/models/demand_model", "prod", BIKES);
  await page.getByRole("tab", { name: "Quality" }).click();
  await resize(page, 1230);
  await shot("model-quality", page.getByText("What was predicted before the truth was known"));
});

test("clusters", async ({ open, page, shot }) => {
  await open("/models/trip_kinds_model", "prod", BIKES);
  await resize(page, 1310);
  await shot("model-clusters", page.getByText("Evening commute").first());
});

test("anomalies", async ({ open, page, shot }) => {
  await open("/models/odd_trips_model", "prod", BIKES);
  await resize(page, 1204);
  await shot("model-anomalies", page.getByText("The strangest rows"));
});
