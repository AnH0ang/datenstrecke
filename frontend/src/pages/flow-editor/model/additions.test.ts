import { expect, test } from "vitest";

import { fileParse, graphDerive, type Plugin } from "@/entities/flow";

import { additionsAfter, additionsFind, EVERYTHING, FAMILIES, familiesOf, suggestionsFor } from "./additions";

const FLOW = `
datasets:
  orders: {connection: project, path: orders.csv}
  log: {connection: warehouse, table: log, mode: append}
transforms:
  prepare: {type: query, inputs: {data: orders}, outputs: {data: prepared}, ops: []}
  write_log: {type: query, inputs: {data: orders}, outputs: {data: log}, ops: []}
  parts: {type: split, inputs: {data: prepared}, outputs: {train: train, test: test}, into: {train: 0.8, test: 0.2}}
  fit: {type: train, inputs: {data: train}, outputs: {model: churn}, target: churned}
  find: {type: train_clusters, inputs: {data: orders}, outputs: {model: kinds}}
  look: {type: train_forecast, inputs: {data: orders}, outputs: {model: demand}, target: amount, time: day, horizon: 7}
  ahead: {type: forecast, inputs: {model: demand, data: orders}, outputs: {data: coming}}
`;
const graph = graphDerive({ "flows/main.yaml": FLOW });
const { byName } = graph;

test("the example is valid", () => expect(fileParse(FLOW).error).toBeFalsy());

test("a dataset offers only what can read it", () => {
  expect(additionsAfter(byName.churn)).toEqual(["predict", "evaluate", "python"]);
  // Nothing measures a model that learned without a target.
  expect(additionsAfter(byName.kinds)).toEqual(["predict", "python"]);
  expect(additionsAfter(byName.orders)).not.toContain("dataset");
  expect(additionsAfter(byName.log)).toEqual([]);
  expect(additionsAfter(undefined)).toEqual(EVERYTHING);
});

test("a type of a plugin is offered for what its ports take, in a family of its own", () => {
  const ports = (kind: "table" | "model") => ({ inputs: { data: { kind, required: true } }, outputs: {}, more: null });
  const plugins: Plugin[] = [
    { type: "fill_days", about: "Adds the days that are missing", ports: ports("table"), lazy: true, starts: {} },
    { type: "compare", about: "", ports: ports("model"), lazy: false, starts: {} },
  ];
  expect(additionsAfter(byName.orders, plugins)).toContain("fill_days");
  expect(additionsAfter(byName.orders, plugins)).not.toContain("compare");
  expect(additionsAfter(byName.churn, plugins)).toEqual(["predict", "evaluate", "python", "compare"]);
  const everything = additionsAfter(undefined, plugins);
  expect(familiesOf(everything).at(-1)).toEqual({ family: "plugins", choices: ["fill_days", "compare"] });
  expect(FAMILIES.plugins).toBe("From packages");
  expect(additionsFind(everything, "days")).toEqual(["fill_days"]);
});

const EMPTY = graphDerive({});
const best = (name: string, from = graph) =>
  suggestionsFor(from.byName[name], additionsAfter(from.byName[name]), from).map((item) => item.choice);

test("the suggestions follow from where the data comes from", () => {
  expect(suggestionsFor(undefined, EVERYTHING, EMPTY)[0]?.choice).toBe("dataset");
  expect(suggestionsFor(byName.orders, additionsAfter(byName.orders), EMPTY).map((item) => item.choice)).toEqual([
    "query",
    "join",
    "filter",
    "sql",
  ]);
  expect(best("test")[0]).toBe("evaluate");
  expect(best("churn")[0]).toBe("predict");
  // Nothing that cannot read the dataset is suggested.
  expect(best("churn")).not.toContain("query");
});

test("what already reads a dataset goes behind what does not", () => {
  expect(best("train", graphDerive({ "flows/main.yaml": FLOW.replace("fit:", "fit_2:") }))[0]).toBe("train_python");
});

test("the project itself says more and more what comes next, and how often", () => {
  const step = (at: number) =>
    `  s${at}: {type: sql, inputs: {t: t${at}}, outputs: {data: r${at}}, query: x}\n` +
    `  q${at}: {type: sync, inputs: {data: orders}, outputs: {data: t${at}}}\n`;
  const project = graphDerive({ "flows/main.yaml": FLOW + [1, 2, 3, 4, 5, 6].map(step).join("") });
  const [first] = suggestionsFor(project.byName.prepared, additionsAfter(project.byName.prepared), project);
  expect(first).toEqual({ choice: "sql", reason: "6× after a table" });
});

test("every choice is in one family", () => {
  expect(
    familiesOf(EVERYTHING)
      .flatMap((item) => item.choices)
      .toSorted(),
  ).toEqual(EVERYTHING.toSorted());
  expect(familiesOf(["predict"]).map((item) => item.family)).toEqual(["models"]);
});

test("a model that forecasts is asked about series, and any other about rows", () => {
  expect(additionsAfter(byName.demand)).toEqual(["forecast", "evaluate", "python"]);
  expect(additionsAfter(byName.churn)).not.toContain("forecast");
  expect(suggestionsFor(byName.demand, additionsAfter(byName.demand), graph)[0]?.choice).toBe("evaluate");
});

test("a text finds a choice by its name first, and by what it is for", () => {
  expect(additionsFind(EVERYTHING, "train").slice(0, 3)).toEqual(["train", "train_auto", "train_python"]);
  expect(additionsFind(EVERYTHING, "automl")).toEqual(["train_auto"]);
  expect(additionsFind(EVERYTHING, "segments")).toEqual(["train_clusters"]);
  expect(additionsFind(EVERYTHING, "outliers")).toEqual(["train_anomalies"]);
  expect(additionsFind(EVERYTHING, "arima")).toEqual(["train_forecast"]);
  expect(additionsFind(EVERYTHING, "forecast")[0]).toBe("forecast");
  expect(additionsFind(EVERYTHING, "join")[0]).toBe("join");
  expect(additionsFind(EVERYTHING, "join")).toEqual(expect.arrayContaining(["join_fuzzy", "query", "sql"]));
  expect(additionsFind(EVERYTHING, "distinct")[0]).toBe("unique");
  expect(additionsFind(EVERYTHING, "polygon")).toEqual(["join_area"]);
  expect(additionsFind(EVERYTHING, "csv")).toEqual(["dataset"]);
  expect(additionsFind(["predict", "evaluate"], "join")).toEqual([]);
});
