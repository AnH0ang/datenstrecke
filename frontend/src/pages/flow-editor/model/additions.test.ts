import { expect, test } from "vitest";

import { fileParse, graphDerive } from "@/entities/flow";

import { additionsAfter, additionsFind, EVERYTHING, familiesOf, suggestionsFor } from "./additions";

const FLOW = `
datasets:
  orders: {connection: project, path: orders.csv}
  log: {connection: warehouse, table: log, mode: append}
transforms:
  prepare: {type: query, inputs: {data: orders}, outputs: {data: prepared}, ops: []}
  write_log: {type: query, inputs: {data: orders}, outputs: {data: log}, ops: []}
  parts: {type: split, inputs: {data: prepared}, outputs: {train: train, test: test}, into: {train: 0.8, test: 0.2}}
  fit: {type: train, inputs: {data: train}, outputs: {model: churn}, target: churned}
`;
const { byName } = graphDerive({ "flows/main.yaml": FLOW });

test("the example is valid", () => expect(fileParse(FLOW).error).toBeFalsy());

test("a dataset offers only what can read it", () => {
  expect(additionsAfter(byName.churn)).toEqual(["predict", "evaluate", "python"]);
  expect(additionsAfter(byName.orders)).not.toContain("dataset");
  expect(additionsAfter(byName.log)).toEqual([]);
  expect(additionsAfter(undefined)).toEqual(EVERYTHING);
});

test("the suggestions follow from where the data comes from", () => {
  const after = (name: string) => suggestionsFor(byName[name], additionsAfter(byName[name]));
  expect(after("orders")).toEqual(["query", "sql", "python"]);
  expect(after("prepared")).toEqual(["query", "split", "train"]);
  expect(after("train")[0]).toBe("train");
  expect(after("churn")[0]).toBe("predict");
  expect(suggestionsFor(undefined, EVERYTHING)[0]).toBe("dataset");
});

test("every choice is in one family", () => {
  expect(
    familiesOf(EVERYTHING)
      .flatMap((item) => item.choices)
      .toSorted(),
  ).toEqual(EVERYTHING.toSorted());
  expect(familiesOf(["predict"]).map((item) => item.family)).toEqual(["models"]);
});

test("a text finds a choice by its name first, and by what it is for", () => {
  expect(additionsFind(EVERYTHING, "train").slice(0, 3)).toEqual(["train", "train_auto", "train_python"]);
  expect(additionsFind(EVERYTHING, "automl")).toEqual(["train_auto"]);
  expect(additionsFind(EVERYTHING, "join")).toEqual(["query", "sql"]);
  expect(additionsFind(EVERYTHING, "csv")).toEqual(["dataset"]);
  expect(additionsFind(["predict", "evaluate"], "join")).toEqual([]);
});
