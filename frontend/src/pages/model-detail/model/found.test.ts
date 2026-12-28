import { expect, test } from "vitest";

import { binsOf, placeOf, reasonsShow, reasonsTell } from "./scores";
import { figuresOf, tabOf, validationHint } from "./found";

test("a page opens with what the model found, and leaves out tabs that need a target", () => {
  expect([tabOf(null, "clustering"), tabOf(null, "regression")]).toEqual(["found", "versions"]);
  expect([tabOf("evaluation", "anomalies"), tabOf("evaluation", "regression")]).toEqual(["found", "evaluation"]);
  expect(tabOf("quality", "clustering")).toBe("found");
  // Another version of the same model can learn from a target.
  expect(tabOf("found", "classification")).toBe("versions");
  expect(tabOf("what-if", "clustering")).toBe("what-if");
});

test("a forecast is measured like other models, but nobody asks it about a single row", () => {
  const tabs = ["found", "training", "evaluation", "quality", "compare"];
  expect(tabs.map((tab) => tabOf(tab, "forecasting"))).toEqual(tabs);
  for (const tab of [null, "what-if", "drift", "explanations"]) expect(tabOf(tab, "forecasting")).toBe("found");
  expect(figuresOf({ task: "forecasting", metrics: { mase: 0.7 } })).toEqual([]);
  expect(validationHint("mase", { task: "forecasting", version: "3" })).toContain("from season to season");
  expect(validationHint("mae", { task: "regression", version: "3" })).toContain("rows");
});

test("the numbers at the top say what was found", () => {
  const values = (task: string, metrics: Record<string, number>) =>
    figuresOf({ task, metrics }).map(([title, value]) => [title, value]);
  expect(values("clustering", { silhouette: 0.4123, clusters: 6 })).toEqual([
    ["Clusters", "6"],
    ["Silhouette", "0.412"],
  ]);
  expect(values("anomalies", { anomalies: 1, share: 0.005 })).toEqual([
    ["Anomalies", "1"],
    ["Share", "0.5%"],
  ]);
  // A function of the project measures nothing.
  expect(values("anomalies", {})).toEqual([
    ["Anomalies", "–"],
    ["Share", "–"],
  ]);
});

test("scores above the limit are marked, and the bar with the limit holds both kinds", () => {
  const edges = [0.3, 0.4, 0.5, 0.6];
  expect(binsOf({ edges, counts: [90, 8, 2], limit: 0.45 }).map((bin) => bin.marked)).toEqual(["none", "some", "all"]);
  expect([placeOf(0.45, edges), placeOf(0.9, edges), placeOf(0.4, [])]).toEqual([expect.closeTo(0.5), 1, 0.4]);
});

test("a strange row says in a few words what is odd about it", () => {
  const reasons = [
    { feature: "hour", value: "21.616666666666667", effect: 0.1 },
    { feature: "rider", value: null, effect: 0.05 },
    { feature: "minutes", value: "12", effect: -0.2 },
  ];
  const values = { hour: 21.616666666666667, rider: null, minutes: 12 };
  expect(reasonsTell(reasonsShow({ reasons, values }))).toBe("hour = 21.62, rider is empty");
});
